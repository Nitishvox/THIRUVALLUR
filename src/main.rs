use std::{
    collections::{HashMap, HashSet},
    env, fs,
    net::SocketAddr,
    path::{Path as FsPath, PathBuf},
    sync::Arc,
    time::Instant,
};

use axum::{
    extract::{Path, Query, Request, State},
    http::{header, StatusCode},
    middleware::{self, Next},
    response::{IntoResponse, Response},
    routing::{get, post},
    Json, Router,
};
use rand::seq::SliceRandom;
use serde::{Deserialize, Serialize};
use tower_http::services::{ServeDir, ServeFile};

const MAX_SEARCH_QUERY_CHARS: usize = 200;
const DEFAULT_SEARCH_LIMIT: usize = 25;
const MAX_SEARCH_LIMIT: usize = 100;
const MAX_CHAT_MESSAGE_CHARS: usize = 500;
const DEFAULT_CHAT_MODEL: &str = "openai/gpt-oss-20b";

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DatasetMetadata {
    pub dataset_version: String,
    pub source_repository: String,
    pub tamil_source: String,
    pub structure_source: String,
    pub english_status: String,
    pub total_kurals: usize,
    pub total_chapters: usize,
    pub total_books: usize,
    pub total_iyals: usize,
    pub review_status_counts: HashMap<String, usize>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct BookInfo {
    pub book_no: u8,
    pub name_en: String,
    pub name_ta: String,
    pub chapter_start: u16,
    pub chapter_end: u16,
    pub chapters_count: usize,
    pub kurals_count: usize,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct IyalInfo {
    pub iyal_id: u8,
    pub book_no: u8,
    pub book_name: String,
    pub order_in_book: u8,
    pub name_ta: String,
    pub name_en: String,
    pub chapter_start: u16,
    pub chapter_end: u16,
    pub chapters_count: usize,
    pub kurals_count: usize,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ChapterInfo {
    pub chapter_number: u16,
    pub chapter_name: String,
    pub chapter_name_ta: String,
    pub book: String,
    pub book_no: u8,
    pub book_ta: String,
    pub iyal_id: u8,
    pub iyal_name: String,
    pub iyal_name_ta: String,
    pub count: usize,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Kural {
    pub id: u16,
    pub book: String,
    pub book_no: u8,
    pub book_ta: String,
    pub iyal_id: u8,
    pub iyal_name: String,
    pub iyal_name_ta: String,
    pub chapter_number: u16,
    pub position: u8,
    pub chapter_name: String,
    pub chapter_name_ta: String,
    pub tamil_line_1: String,
    pub tamil_line_2: String,
    pub tamil_text: String,
    pub english_text: String,
    pub review_status: String,
}

#[derive(Debug, Clone, Deserialize)]
struct RawDataset {
    metadata: DatasetMetadata,
    books: Vec<BookInfo>,
    iyals: Vec<IyalInfo>,
    chapters: Vec<ChapterInfo>,
    kurals: Vec<Kural>,
}

#[derive(Debug, Clone)]
pub struct AppState {
    pub metadata: DatasetMetadata,
    pub books: Vec<BookInfo>,
    pub iyals: Vec<IyalInfo>,
    pub chapters: Vec<ChapterInfo>,
    pub kurals: Vec<Kural>,
    pub kurals_by_id: HashMap<u16, usize>,
    pub http_client: reqwest::Client,
    pub groq_api_key: Option<String>,
    pub groq_chat_model: String,
}

fn load_dotenv_file(path: &FsPath) {
    let Ok(contents) = fs::read_to_string(path) else {
        return;
    };
    for raw_line in contents.lines() {
        let line = raw_line.trim();
        if line.is_empty() || line.starts_with('#') {
            continue;
        }
        if let Some((key, value)) = line.split_once('=') {
            let k = key.trim();
            let v = value.trim().trim_matches('"').trim_matches('\'');
            if !k.is_empty() && env::var_os(k).is_none() {
                env::set_var(k, v);
            }
        }
    }
}

impl AppState {
    pub fn load_from_path(path: &PathBuf) -> Result<Self, String> {
        let raw = fs::read_to_string(path)
            .map_err(|err| format!("Failed to read dataset at {}: {err}", path.display()))?;
        let parsed: RawDataset = serde_json::from_str(&raw)
            .map_err(|err| format!("Failed to parse dataset JSON at {}: {err}", path.display()))?;

        if parsed.kurals.len() != 1330 {
            return Err(format!(
                "Invalid dataset: expected 1330 kurals, found {}",
                parsed.kurals.len()
            ));
        }
        if parsed.chapters.len() != 133 {
            return Err(format!(
                "Invalid dataset: expected 133 chapters, found {}",
                parsed.chapters.len()
            ));
        }

        let mut kurals_by_id = HashMap::with_capacity(parsed.kurals.len());
        for (idx, k) in parsed.kurals.iter().enumerate() {
            if kurals_by_id.insert(k.id, idx).is_some() {
                return Err(format!("Invalid dataset: duplicate kural id {}", k.id));
            }
        }

        let groq_api_key = env::var("GROQ_API_KEY").ok().filter(|s| !s.trim().is_empty());
        let raw_model = env::var("GROQ_CHAT_MODEL")
            .or_else(|_| env::var("MODEL"))
            .unwrap_or_else(|_| DEFAULT_CHAT_MODEL.to_string());
        let groq_chat_model = raw_model
            .strip_prefix("groq/")
            .unwrap_or(&raw_model)
            .to_string();

        Ok(Self {
            metadata: parsed.metadata,
            books: parsed.books,
            iyals: parsed.iyals,
            chapters: parsed.chapters,
            kurals: parsed.kurals,
            kurals_by_id,
            http_client: reqwest::Client::new(),
            groq_api_key,
            groq_chat_model,
        })
    }

    pub fn is_casual_message(message: &str) -> bool {
        let normalized: String = message
            .to_lowercase()
            .chars()
            .map(|c| {
                if c.is_alphanumeric() || ('\u{0B80}'..='\u{0BFF}').contains(&c) || c == '\'' {
                    c
                } else {
                    ' '
                }
            })
            .collect();
        let cleaned = normalized.split_whitespace().collect::<Vec<_>>().join(" ");
        if cleaned.is_empty() {
            return true;
        }
        const CASUAL_PHRASES: &[&str] = &[
            "hi", "hii", "hiii", "hello", "hey", "heyy", "yo", "sup", "vanakkam",
            "வணக்கம்", "namaste", "good morning", "good afternoon", "good evening",
            "good night", "how are you", "how r u", "whats up", "what's up",
            "thanks", "thank you", "thx", "ok", "okay", "k", "cool", "nice",
            "great", "bye", "goodbye", "see you", "who are you", "what can you do",
        ];
        if CASUAL_PHRASES.contains(&cleaned.as_str()) {
            return true;
        }
        let filler: HashSet<&str> = [
            "hi", "hello", "hey", "vanakkam", "namaste", "thanks", "thank", "you",
            "ok", "okay", "bye", "good", "morning", "afternoon", "evening", "night",
            "bro", "sir", "madam", "dear", "yes", "no", "fine", "great", "nice",
            "cool", "how", "are", "whats", "up", "i", "am", "im",
        ]
        .into_iter()
        .collect();
        let words: Vec<&str> = cleaned.split_whitespace().collect();
        words.len() <= 3 && words.iter().all(|w| filler.contains(w))
    }

    fn word_hit(token: &str, text: &str) -> bool {
        if token.chars().any(|c| ('\u{0B80}'..='\u{0BFF}').contains(&c)) {
            return text.contains(token);
        }
        text.split(|c: char| !c.is_alphanumeric())
            .any(|w| w == token)
    }

    pub fn select_relevant_kurals(&self, message: &str, limit: usize) -> Vec<Kural> {
        if Self::is_casual_message(message) {
            return Vec::new();
        }

        let mut selected = Vec::new();
        let mut seen = HashSet::new();

        // Check for explicit numbers when user mentions a kural number
        for token in message.split(|c: char| !c.is_ascii_digit()) {
            if token.is_empty() {
                continue;
            }
            if let Ok(kid) = token.parse::<u16>() {
                if (1..=1330).contains(&kid) && seen.insert(kid) {
                    if let Some(&idx) = self.kurals_by_id.get(&kid) {
                        selected.push(self.kurals[idx].clone());
                        if selected.len() >= limit {
                            return selected;
                        }
                    }
                }
            }
        }

        let stopwords: HashSet<&str> = [
            "a", "an", "the", "is", "are", "was", "were", "be", "been", "to", "of",
            "in", "on", "for", "and", "or", "with", "how", "what", "why", "when",
            "where", "who", "which", "should", "can", "could", "would", "do", "does",
            "did", "about", "me", "my", "we", "you", "your", "our", "they", "them",
            "their", "it", "this", "that", "these", "those", "tell", "explain", "give",
            "please", "kural", "thirukkural", "meaning", "describe", "thing", "things",
            "like", "make", "one", "some", "any", "from", "by", "as", "at",
            "hi", "hello", "hey", "vanakkam", "namaste", "thanks", "thank", "ok",
            "okay", "bye", "good", "morning", "afternoon", "evening", "night", "bro",
            "sir", "madam", "dear", "yes", "no", "fine", "great", "nice", "cool",
        ]
        .into_iter()
        .collect();

        let tokens: Vec<String> = message
            .split(|c: char| !c.is_alphanumeric() && !(('\u{0B80}'..='\u{0BFF}').contains(&c)))
            .map(|t| t.to_lowercase())
            .filter(|t| t.chars().count() > 1 && !stopwords.contains(t.as_str()))
            .collect();

        if !tokens.is_empty() {
            let mut scored: Vec<(usize, u16, &Kural)> = Vec::new();
            for k in &self.kurals {
                if seen.contains(&k.id) {
                    continue;
                }
                let ch_text = format!("{} {} {}", k.chapter_name, k.chapter_name_ta, k.iyal_name).to_lowercase();
                let en_text = k.english_text.to_lowercase();
                let mut score = 0usize;
                for tok in &tokens {
                    if Self::word_hit(tok, &ch_text) {
                        score += 4;
                    }
                    if Self::word_hit(tok, &en_text) {
                        score += 3;
                    }
                    if Self::word_hit(tok, &k.tamil_text) {
                        score += 5;
                    }
                }
                if score > 0 {
                    scored.push((score, k.id, k));
                }
            }
            scored.sort_by(|a, b| b.0.cmp(&a.0).then_with(|| a.1.cmp(&b.1)));
            for (_, id, k) in scored {
                if seen.insert(id) {
                    selected.push(k.clone());
                    if selected.len() >= limit {
                        return selected;
                    }
                }
            }
        }

        selected.truncate(limit);
        selected
    }
}

#[derive(Debug, Serialize)]
struct ErrorBody {
    error: String,
}

struct ApiError {
    status: StatusCode,
    message: String,
}

impl ApiError {
    fn bad_request(msg: impl Into<String>) -> Self {
        Self {
            status: StatusCode::BAD_REQUEST,
            message: msg.into(),
        }
    }

    fn not_found(msg: impl Into<String>) -> Self {
        Self {
            status: StatusCode::NOT_FOUND,
            message: msg.into(),
        }
    }

    fn service_unavailable(msg: impl Into<String>) -> Self {
        Self {
            status: StatusCode::SERVICE_UNAVAILABLE,
            message: msg.into(),
        }
    }

    fn bad_gateway(msg: impl Into<String>) -> Self {
        Self {
            status: StatusCode::BAD_GATEWAY,
            message: msg.into(),
        }
    }
}

impl IntoResponse for ApiError {
    fn into_response(self) -> Response {
        (self.status, Json(ErrorBody { error: self.message })).into_response()
    }
}

#[derive(Debug, Serialize)]
struct HealthResponse {
    status: &'static str,
    kurals_count: usize,
    chapters_count: usize,
    books_count: usize,
    iyals_count: usize,
}

#[derive(Debug, Deserialize)]
struct KuralsQuery {
    chapter: Option<String>,
}

#[derive(Debug, Serialize)]
struct KuralsListResponse {
    count: usize,
    chapter: Option<u16>,
    kurals: Vec<Kural>,
}

#[derive(Debug, Deserialize)]
struct SearchQuery {
    q: Option<String>,
    limit: Option<usize>,
}

#[derive(Debug, Serialize)]
struct SearchResponse {
    query: String,
    count: usize,
    results: Vec<Kural>,
}

#[derive(Debug, Serialize)]
struct ChaptersResponse {
    count: usize,
    books: Vec<BookInfo>,
    chapters: Vec<ChapterInfo>,
}

#[derive(Debug, Serialize)]
struct ValuesResponse {
    metadata: DatasetMetadata,
    books: Vec<BookInfo>,
    iyals: Vec<IyalInfo>,
}

#[derive(Debug, Deserialize)]
struct ChatHistoryItem {
    role: String,
    content: String,
}

#[derive(Debug, Deserialize)]
struct ChatRequest {
    message: String,
    #[serde(default)]
    history: Vec<ChatHistoryItem>,
}

#[derive(Debug, Serialize)]
struct ChatResponse {
    reply: String,
    kurals: Vec<Kural>,
    model: String,
}

#[derive(Debug, Serialize)]
struct GroqMessage {
    role: String,
    content: String,
}

#[derive(Debug, Serialize)]
struct GroqChatPayload {
    model: String,
    messages: Vec<GroqMessage>,
    max_tokens: u32,
    temperature: f32,
}

#[derive(Debug, Deserialize)]
struct GroqChoiceMessage {
    content: Option<String>,
}

#[derive(Debug, Deserialize)]
struct GroqChoice {
    message: GroqChoiceMessage,
}

#[derive(Debug, Deserialize)]
struct GroqChatResponse {
    choices: Vec<GroqChoice>,
}

async fn health(State(state): State<Arc<AppState>>) -> Json<HealthResponse> {
    Json(HealthResponse {
        status: "ok",
        kurals_count: state.kurals.len(),
        chapters_count: state.chapters.len(),
        books_count: state.books.len(),
        iyals_count: state.iyals.len(),
    })
}

async fn list_kurals(
    State(state): State<Arc<AppState>>,
    Query(params): Query<KuralsQuery>,
) -> Result<Json<KuralsListResponse>, ApiError> {
    if let Some(raw_chapter) = params.chapter {
        let trimmed = raw_chapter.trim();
        if !trimmed.is_empty() {
            let chapter_no: u16 = trimmed
                .parse()
                .map_err(|_| ApiError::bad_request("Parameter 'chapter' must be an integer between 1 and 133."))?;
            if !(1..=133).contains(&chapter_no) {
                return Err(ApiError::bad_request("Parameter 'chapter' must be between 1 and 133."));
            }
            let filtered: Vec<Kural> = state
                .kurals
                .iter()
                .filter(|k| k.chapter_number == chapter_no)
                .cloned()
                .collect();
            return Ok(Json(KuralsListResponse {
                count: filtered.len(),
                chapter: Some(chapter_no),
                kurals: filtered,
            }));
        }
    }

    Ok(Json(KuralsListResponse {
        count: state.kurals.len(),
        chapter: None,
        kurals: state.kurals.clone(),
    }))
}

async fn get_kural_by_id(
    State(state): State<Arc<AppState>>,
    Path(raw_id): Path<String>,
) -> Result<Json<Kural>, ApiError> {
    let kural_id: u16 = raw_id
        .trim()
        .parse()
        .map_err(|_| ApiError::bad_request("Kural ID must be a positive integer."))?;

    let idx = state
        .kurals_by_id
        .get(&kural_id)
        .ok_or_else(|| ApiError::not_found(format!("Kural {kural_id} was not found.")))?;

    Ok(Json(state.kurals[*idx].clone()))
}

async fn random_kural(State(state): State<Arc<AppState>>) -> Result<Json<Kural>, ApiError> {
    let mut rng = rand::thread_rng();
    let kural = state
        .kurals
        .choose(&mut rng)
        .ok_or_else(|| ApiError::not_found("No kurals available."))?;
    Ok(Json(kural.clone()))
}

async fn search_kurals(
    State(state): State<Arc<AppState>>,
    Query(params): Query<SearchQuery>,
) -> Result<Json<SearchResponse>, ApiError> {
    let raw = params.q.unwrap_or_default();
    let trimmed = raw.trim().to_string();

    if trimmed.chars().count() > MAX_SEARCH_QUERY_CHARS {
        return Err(ApiError::bad_request(format!(
            "Search query exceeds maximum length of {MAX_SEARCH_QUERY_CHARS} characters."
        )));
    }

    if trimmed.is_empty() {
        return Ok(Json(SearchResponse {
            query: String::new(),
            count: 0,
            results: Vec::new(),
        }));
    }

    let limit = params
        .limit
        .unwrap_or(DEFAULT_SEARCH_LIMIT)
        .clamp(1, MAX_SEARCH_LIMIT);

    let q_lower = trimmed.to_lowercase();
    let mut results = Vec::new();

    for k in &state.kurals {
        let matched = k.english_text.to_lowercase().contains(&q_lower)
            || k.chapter_name.to_lowercase().contains(&q_lower)
            || k.iyal_name.to_lowercase().contains(&q_lower)
            || k.tamil_text.contains(&trimmed)
            || k.chapter_name_ta.contains(&trimmed);

        if matched {
            results.push(k.clone());
            if results.len() >= limit {
                break;
            }
        }
    }

    Ok(Json(SearchResponse {
        query: trimmed,
        count: results.len(),
        results,
    }))
}

async fn list_chapters(State(state): State<Arc<AppState>>) -> Json<ChaptersResponse> {
    Json(ChaptersResponse {
        count: state.chapters.len(),
        books: state.books.clone(),
        chapters: state.chapters.clone(),
    })
}

async fn get_values(State(state): State<Arc<AppState>>) -> Json<ValuesResponse> {
    Json(ValuesResponse {
        metadata: state.metadata.clone(),
        books: state.books.clone(),
        iyals: state.iyals.clone(),
    })
}

async fn get_facts(State(state): State<Arc<AppState>>) -> Json<serde_json::Value> {
    let mut exact_4_3 = 0usize;
    let mut total_tokens = 0usize;
    let mut unique_words: HashSet<&str> = HashSet::new();
    let mut start_chars: HashMap<char, usize> = HashMap::new();
    let mut word_counts: HashMap<&str, usize> = HashMap::new();
    let mut shortest: Option<(usize, &Kural)> = None;
    let mut longest: Option<(usize, &Kural)> = None;

    for k in &state.kurals {
        if k.tamil_line_1.split_whitespace().count() == 4 && k.tamil_line_2.split_whitespace().count() == 3 {
            exact_4_3 += 1;
        }
        for w in k.tamil_text.split_whitespace() {
            total_tokens += 1;
            unique_words.insert(w);
            *word_counts.entry(w).or_insert(0) += 1;
        }
        if let Some(ch) = k.tamil_line_1.trim().chars().next() {
            *start_chars.entry(ch).or_insert(0) += 1;
        }
        let char_len = k.tamil_text.chars().filter(|&c| c != '\n').count();
        if shortest.map_or(true, |(len, _)| char_len < len) {
            shortest = Some((char_len, k));
        }
        if longest.map_or(true, |(len, _)| char_len > len) {
            longest = Some((char_len, k));
        }
    }

    let mut top_chars: Vec<(char, usize)> = start_chars.into_iter().collect();
    top_chars.sort_by(|a, b| b.1.cmp(&a.1));
    top_chars.truncate(6);

    let mut top_words: Vec<(&str, usize)> = word_counts.into_iter().collect();
    top_words.sort_by(|a, b| b.1.cmp(&a.1));
    top_words.truncate(8);

    Json(serde_json::json!({
        "corpus": {
            "total_kurals": state.kurals.len(),
            "total_chapters": state.chapters.len(),
            "total_books": state.books.len(),
            "total_iyals": state.iyals.len(),
            "exact_4_plus_3_seer_kurals": exact_4_3,
            "total_tamil_tokens": total_tokens,
            "unique_tamil_words": unique_words.len(),
            "shortest_kural": shortest.map(|(chars, k)| serde_json::json!({
                "id": k.id, "chars": chars, "tamil_text": k.tamil_text, "english_text": k.english_text
            })),
            "longest_kural": longest.map(|(chars, k)| serde_json::json!({
                "id": k.id, "chars": chars, "tamil_text": k.tamil_text, "english_text": k.english_text
            })),
            "top_starting_chars": top_chars.into_iter().map(|(c, cnt)| serde_json::json!({"char": c.to_string(), "count": cnt})).collect::<Vec<_>>(),
            "top_tamil_words": top_words.into_iter().map(|(w, cnt)| serde_json::json!({"word": w, "count": cnt})).collect::<Vec<_>>(),
        },
        "books": state.books,
        "iyals": state.iyals,
        "voice_stack": {
            "asr_name": "AI4Bharat IndicConformer",
            "asr_url": "https://ai4bharat.iitm.ac.in/areas/model/ASR/IndicConformer/",
            "monolingual_ta_model": "ai4bharat/indicconformer_stt_ta_hybrid_ctc_rnnt_large",
            "monolingual_ta_params": "~120M (17 Conformer blocks, 512 dim, Hybrid CTC-RNNT)",
            "multilingual_model": "ai4bharat/indic-conformer-600m-multilingual",
            "multilingual_params": "~600M (22 scheduled Indian languages including Tamil)",
            "audio_format": "16 kHz mono PCM WAV",
            "tts_model": "ai4bharat/indic-parler-tts + Browser ta-IN SpeechSynthesis",
            "license": "MIT Open Source (Zero API cost)"
        }
    }))
}

#[derive(Debug, Deserialize)]
struct WellbeingRequest {
    #[serde(default)]
    query: String,
    theme: Option<String>,
}

async fn wellbeing_guide(
    State(state): State<Arc<AppState>>,
    Json(req): Json<WellbeingRequest>,
) -> Result<Json<serde_json::Value>, ApiError> {
    let query = req.query.trim().to_string();
    let theme = req.theme.as_deref().map(str::trim).filter(|s| !s.is_empty());
    if query.is_empty() && theme.is_none() {
        return Err(ApiError::bad_request("Provide a Tamil/English well-being query or theme."));
    }
    if query.chars().count() > MAX_CHAT_MESSAGE_CHARS {
        return Err(ApiError::bad_request("Query exceeds maximum length."));
    }

    let q_lower = query.to_lowercase();
    let detected = theme.or_else(|| {
        if q_lower.contains("anger") || q_lower.contains("சினம்") || q_lower.contains("கோபம்") {
            Some("anger")
        } else if q_lower.contains("health") || q_lower.contains("medicine") || q_lower.contains("மருந்து") || q_lower.contains("உடல்") {
            Some("health")
        } else if q_lower.contains("gratitude") || q_lower.contains("happy") || q_lower.contains("நன்றி") || q_lower.contains("மகிழ்ச்சி") {
            Some("gratitude")
        } else if q_lower.contains("friend") || q_lower.contains("lonely") || q_lower.contains("நட்பு") || q_lower.contains("தனிமை") {
            Some("connection")
        } else if q_lower.contains("stress") || q_lower.contains("calm") || q_lower.contains("அமைதி") || q_lower.contains("மன") {
            Some("calm")
        } else {
            None
        }
    });

    let (title_ta, title_en, ids, practice_ta, practice_en) = match detected {
        Some("anger") => (
            "சினம் தணிப்பு", "Anger Control & Emotional Balance", vec![301u16, 303, 305],
            "பேசுவதற்கு முன் ஒரு நிமிடம் மௌனமாக மூச்சு விடுங்கள்.",
            "Pause for 60 seconds before reacting; guarding against anger protects your inner peace first."
        ),
        Some("health") => (
            "உடல் நலம் & உணவு ஒழுக்கம்", "Holistic Health & Mindful Living", vec![941u16, 942, 943],
            "முன் உண்டது செரித்த பின்னரே அளவோடு உண்ணுங்கள் (குறள் 942).",
            "Eat mindfully only when truly hungry (Kural #942), hydrate well, and give your body unhurried rest."
        ),
        Some("gratitude") => (
            "நன்றி & மனமகிழ்ச்சி", "Gratitude, Joy & Kind Speech", vec![101u16, 102, 93],
            "இன்று உங்களுக்கு உதவிய ஒருவருக்கு இனிய சொல்லால் நன்றி கூறுங்கள் (குறள் 93 & 102).",
            "Thank one person sincerely today with warm, kind words (Kural #93 & #102)."
        ),
        Some("connection") => (
            "நல்லுறவு & நட்பு", "Meaningful Connection & Friendship", vec![781u16, 783, 991],
            "நல்ல பண்புடைய ஒரு நண்பரிடம் மனம் விட்டுப் பேசுங்கள் (குறள் 783).",
            "Reach out to a trusted friend—genuine friendship deepens every time you connect (Kural #783)."
        ),
        _ => (
            "மன அமைதி & பொறுமை", "Calm, Patience & Resilience", vec![122u16, 151, 621],
            "4 விநாடி மூச்சை உள்ளிழுத்து, 4 விநாடி நிறுத்தி, 4 விநாடி மெதுவாக வெளியிடுங்கள்.",
            "Take three slow 4-4-4 breaths and recall Kural #621: meet adversity with a steady smile."
        ),
    };

    let mut kurals: Vec<Kural> = if detected.is_some() || query.is_empty() {
        ids.iter().filter_map(|id| state.kurals_by_id.get(id).map(|&idx| state.kurals[idx].clone())).collect()
    } else {
        let found = state.select_relevant_kurals(&query, 3);
        if found.is_empty() {
            ids.iter().filter_map(|id| state.kurals_by_id.get(id).map(|&idx| state.kurals[idx].clone())).collect()
        } else {
            found
        }
    };
    if kurals.is_empty() {
        kurals.push(state.kurals[0].clone());
    }

    let bullets_ta = kurals.iter().map(|k| format!("குறள் {} ({}): {} {}", k.id, k.chapter_name_ta, k.tamil_line_1, k.tamil_line_2)).collect::<Vec<_>>().join(" ");
    let bullets_en = kurals.iter().map(|k| format!("- **Kural #{}** (*{}* · {}): {}", k.id, k.chapter_name, k.chapter_name_ta, k.english_text)).collect::<Vec<_>>().join("\n");
    let tamil_speech = format!("வணக்கம். {} குறித்த திருவள்ளுவர் வழிகாட்டுதல். {} நடைமுறைப் பயிற்சி: {}", title_ta, bullets_ta, practice_ta);
    let reply = format!("### {} · {}\n\n{}\n\n**தமிழ் பயிற்சி (Tamil Practice):** {}\n\n**Practical Step:** {}", title_ta, title_en, bullets_en, practice_ta, practice_en);

    Ok(Json(serde_json::json!({
        "theme": detected.unwrap_or("calm"),
        "title_ta": title_ta,
        "title_en": title_en,
        "reply": reply,
        "tamil_speech": tamil_speech,
        "practice_ta": practice_ta,
        "practice_en": practice_en,
        "kurals": kurals,
        "mode": "local-open-corpus"
    })))
}

async fn chat_with_kural(
    State(state): State<Arc<AppState>>,
    Json(req): Json<ChatRequest>,
) -> Result<Json<ChatResponse>, ApiError> {
    let message = req.message.trim().to_string();
    if message.is_empty() {
        return Err(ApiError::bad_request("Please enter a question."));
    }
    if message.chars().count() > MAX_CHAT_MESSAGE_CHARS {
        return Err(ApiError::bad_request(format!(
            "Message exceeds maximum length of {MAX_CHAT_MESSAGE_CHARS} characters."
        )));
    }

    let kurals = state.select_relevant_kurals(&message, 3);
    let Some(api_key) = state.groq_api_key.as_ref() else {
        let reply = if kurals.is_empty() {
            "Vanakkam! வணக்கம்! Running in Free Local Open-Source Mode. Ask about stress, anger, health, gratitude, friendship, or any Kural number (1–1330).".to_string()
        } else {
            let bullets = kurals
                .iter()
                .map(|k| format!("- **Kural #{}** (*{}* · {}): {}", k.id, k.chapter_name, k.chapter_name_ta, k.english_text))
                .collect::<Vec<_>>()
                .join("\n");
            format!("Here is verified Thirukkural wisdom matching your query:\n\n{bullets}")
        };
        return Ok(Json(ChatResponse {
            reply,
            kurals,
            model: "local-open-corpus".to_string(),
        }));
    };
    let system_prompt = if kurals.is_empty() {
        "You are Thirukkural AI, a warm, concise assistant for the Thirukkural \
        (1,330 classical Tamil couplets across Virtue, Wealth, and Love).\n\n\
        Instructions:\n\
        - The user sent a greeting, acknowledgement, or general chat message, so respond \
        naturally and briefly in 1-3 friendly sentences.\n\
        - Do NOT quote or invent random Kural numbers or couplets for a simple greeting.\n\
        - Invite them to ask about a topic (e.g., anger, leadership, friendship, gratitude) \
        or a specific Kural number (1-1330)."
            .to_string()
    } else {
        let context_blocks: Vec<String> = kurals
            .iter()
            .map(|k| {
                format!(
                    "Kural #{} | Book: {} ({}) | Iyal: {} | Chapter {}: {}\nTamil: {} / {}\nEnglish: {}",
                    k.id, k.book, k.book_ta, k.iyal_name,
                    k.chapter_number, k.chapter_name,
                    k.tamil_line_1, k.tamil_line_2, k.english_text
                )
            })
            .collect();

        format!(
            "You are Thirukkural AI, a wise, practical assistant grounded in Thiruvalluvar's Thirukkural.\n\n\
            Instructions:\n\
            1. Rely ONLY on the verified Kurals provided below—never invent Kural IDs or Tamil text.\n\
            2. The UI already renders the full Kural cards right above your answer, so do NOT repeat \
            raw couplet blocks; instead provide:\n\
               - A direct, empathetic 1-2 sentence answer.\n\
               - Concise bullet points explaining how each cited Kural (#ID) applies.\n\
               - One clear practical takeaway.\n\
            3. Keep formatting clean (short paragraphs and simple bullets, no markdown tables).\n\n\
            Verified Kurals:\n{}",
            context_blocks.join("\n\n---\n\n")
        )
    };

    let mut messages = vec![GroqMessage {
        role: "system".to_string(),
        content: system_prompt,
    }];

    let start_idx = req.history.len().saturating_sub(6);
    for turn in &req.history[start_idx..] {
        let content = turn.content.trim();
        if (turn.role == "user" || turn.role == "assistant") && !content.is_empty() {
            messages.push(GroqMessage {
                role: turn.role.clone(),
                content: content.chars().take(500).collect(),
            });
        }
    }
    messages.push(GroqMessage {
        role: "user".to_string(),
        content: message,
    });

    let payload = GroqChatPayload {
        model: state.groq_chat_model.clone(),
        messages,
        max_tokens: 1400,
        temperature: 0.4,
    };

    let resp = state
        .http_client
        .post("https://api.groq.com/openai/v1/chat/completions")
        .bearer_auth(api_key)
        .json(&payload)
        .send()
        .await
        .map_err(|_| ApiError::bad_gateway("Unable to reach Groq chat service right now."))?;

    if !resp.status().is_success() {
        return Err(ApiError::bad_gateway(
            "Groq chat service returned an error response.",
        ));
    }

    let body: GroqChatResponse = resp
        .json()
        .await
        .map_err(|_| ApiError::bad_gateway("Invalid response from Groq chat service."))?;

    let reply_text = body
        .choices
        .into_iter()
        .next()
        .and_then(|c| c.message.content)
        .map(|s| s.trim().to_string())
        .filter(|s| !s.is_empty())
        .unwrap_or_else(|| {
            if let Some(first) = kurals.first() {
                format!(
                    "Based on Kural #{} ({}): {}",
                    first.id, first.chapter_name, first.english_text
                )
            } else {
                "Vanakkam! Ask me about any life topic or Kural number (1-1330), and I will share relevant Kurals and their meaning.".to_string()
            }
        });

    Ok(Json(ChatResponse {
        reply: reply_text,
        kurals,
        model: state.groq_chat_model.clone(),
    }))
}

#[derive(Debug, Deserialize)]
struct VoiceAgentRequest {
    message: String,
    #[serde(default)]
    history: Vec<ChatHistoryItem>,
    #[serde(default = "default_voice_lang")]
    language: String,
}

fn default_voice_lang() -> String {
    "ta".to_string()
}

async fn voice_agent_turn(
    State(state): State<Arc<AppState>>,
    Json(req): Json<VoiceAgentRequest>,
) -> Result<Json<serde_json::Value>, ApiError> {
    let message = req.message.trim().to_string();
    if message.is_empty() {
        return Err(ApiError::bad_request("Please speak or type a message."));
    }
    if message.chars().count() > MAX_CHAT_MESSAGE_CHARS {
        return Err(ApiError::bad_request(format!(
            "Message exceeds maximum length of {MAX_CHAT_MESSAGE_CHARS} characters."
        )));
    }

    let lang = req.language.trim();
    let spoken_lang = if lang == "en" { "en-IN" } else { "ta-IN" };
    let is_casual = AppState::is_casual_message(&message);
    let kurals = if is_casual {
        Vec::new()
    } else {
        let mut found = state.select_relevant_kurals(&message, 2);
        if found.is_empty() {
            if let Some(&idx) = state.kurals_by_id.get(&621) {
                found.push(state.kurals[idx].clone());
            }
        }
        found
    };

    let local_spoken = if kurals.is_empty() {
        if lang == "en" {
            "Vanakkam! I am your Thirukkural Well-being Voice Agent. Share how you feel or ask about any Kural.".to_string()
        } else {
            "வணக்கம்! நான் திருக்குறள் நலவாழ்வு குரல் துணை. உங்கள் மனநிலை அல்லது வாழ்க்கை கேள்வியைச் சொல்லுங்கள்.".to_string()
        }
    } else if lang == "en" {
        let k0 = &kurals[0];
        format!("Kural {} from {} teaches: {}", k0.id, k0.chapter_name, k0.english_text)
    } else {
        let k0 = &kurals[0];
        format!(
            "வணக்கம். {} அதிகாரத்தில் குறள் {}: {} {}",
            k0.chapter_name_ta, k0.id, k0.tamil_line_1, k0.tamil_line_2
        )
    };

    if let Some(api_key) = state.groq_api_key.as_ref() {
        let lang_hint = if lang == "en" {
            "Respond warmly in concise spoken English (2-3 sentences), referencing the verified Kural."
        } else {
            "Respond warmly in natural spoken Tamil (தமிழ்) in 2-3 short sentences without markdown."
        };
        let context_blocks: Vec<String> = kurals
            .iter()
            .map(|k| format!("Kural #{} ({} / {}): {} {} — {}", k.id, k.chapter_name_ta, k.chapter_name, k.tamil_line_1, k.tamil_line_2, k.english_text))
            .collect();
        let system_prompt = format!(
            "You are Thiruvalluvar Live Voice Agent, a calm well-being companion grounded strictly in the Thirukkural.\n\
            - {lang_hint}\n\
            - Never use markdown bullets, asterisks, or headings.\n\
            - Never invent Kural numbers outside the verified context.\n\n\
            Verified Kurals:\n{}",
            if context_blocks.is_empty() { "None (greeting)".to_string() } else { context_blocks.join("\n") }
        );

        let mut messages = vec![GroqMessage { role: "system".to_string(), content: system_prompt }];
        let start_idx = req.history.len().saturating_sub(6);
        for turn in &req.history[start_idx..] {
            let content = turn.content.trim();
            if (turn.role == "user" || turn.role == "assistant") && !content.is_empty() {
                messages.push(GroqMessage {
                    role: turn.role.clone(),
                    content: content.chars().take(400).collect(),
                });
            }
        }
        messages.push(GroqMessage { role: "user".to_string(), content: message });

        let payload = GroqChatPayload {
            model: state.groq_chat_model.clone(),
            messages,
            max_tokens: 600,
            temperature: 0.45,
        };
        if let Ok(resp) = state
            .http_client
            .post("https://api.groq.com/openai/v1/chat/completions")
            .bearer_auth(api_key)
            .json(&payload)
            .send()
            .await
        {
            if resp.status().is_success() {
                if let Ok(body) = resp.json::<GroqChatResponse>().await {
                    if let Some(txt) = body.choices.into_iter().next().and_then(|c| c.message.content) {
                        let clean = txt.trim().replace(['*', '#', '`'], "");
                        if !clean.is_empty() {
                            return Ok(Json(serde_json::json!({
                                "reply": clean,
                                "spoken_reply": clean,
                                "spoken_lang": spoken_lang,
                                "kurals": kurals,
                                "theme": "voice-llm",
                                "model": state.groq_chat_model
                            })));
                        }
                    }
                }
            }
        }
    }

    Ok(Json(serde_json::json!({
        "reply": local_spoken,
        "spoken_reply": local_spoken,
        "spoken_lang": spoken_lang,
        "kurals": kurals,
        "theme": if is_casual { "greeting" } else { "wellbeing" },
        "model": "local-open-corpus"
    })))
}

async fn api_not_found() -> ApiError {
    ApiError::not_found("API endpoint not found.")
}

async fn request_logger(req: Request, next: Next) -> Response {
    let method = req.method().clone();
    let path = req.uri().path().to_owned();
    let start = Instant::now();
    let response = next.run(req).await;
    let status = response.status().as_u16();
    let elapsed_ms = start.elapsed().as_secs_f64() * 1000.0;
    println!("{method} {path} -> {status} ({elapsed_ms:.2} ms)");
    response
}

async fn security_headers(req: Request, next: Next) -> Response {
    let mut response = next.run(req).await;
    response.headers_mut().insert(
        header::X_CONTENT_TYPE_OPTIONS,
        header::HeaderValue::from_static("nosniff"),
    );
    response
}

pub fn build_router(state: Arc<AppState>, static_dir: PathBuf) -> Router {
    let api = Router::new()
        .route("/health", get(health))
        .route("/kurals", get(list_kurals))
        .route("/kurals/random", get(random_kural))
        .route("/kurals/:id", get(get_kural_by_id))
        .route("/search", get(search_kurals))
        .route("/chapters", get(list_chapters))
        .route("/values", get(get_values))
        .route("/facts", get(get_facts))
        .route("/wellbeing", post(wellbeing_guide))
        .route("/voice/agent", post(voice_agent_turn))
        .route("/chat", post(chat_with_kural))
        .fallback(api_not_found)
        .with_state(state);

    let index_file = static_dir.join("index.html");
    let static_service = ServeDir::new(static_dir).not_found_service(ServeFile::new(index_file));

    Router::new()
        .nest("/api", api)
        .fallback_service(static_service)
        .layer(middleware::from_fn(security_headers))
        .layer(middleware::from_fn(request_logger))
}

#[tokio::main]
async fn main() {
    load_dotenv_file(FsPath::new(".env"));
    load_dotenv_file(FsPath::new("crewai_app/.env"));

    let port: u16 = env::var("PORT")
        .ok()
        .and_then(|v| v.parse().ok())
        .unwrap_or(3000);

    let data_path = PathBuf::from(env::var("DATA_PATH").unwrap_or_else(|_| "data/kurals.json".to_string()));
    let static_dir = PathBuf::from(env::var("STATIC_DIR").unwrap_or_else(|_| "static".to_string()));

    let state = match AppState::load_from_path(&data_path) {
        Ok(loaded) => Arc::new(loaded),
        Err(err) => {
            eprintln!("Startup aborted: {err}");
            std::process::exit(1);
        }
    };

    println!(
        "Loaded {} kurals across {} chapters from {}",
        state.kurals.len(),
        state.chapters.len(),
        data_path.display()
    );

    let app = build_router(state, static_dir);
    let addr = SocketAddr::from(([0, 0, 0, 0], port));
    println!("Thirukkural server listening on http://{addr}");

    let listener = tokio::net::TcpListener::bind(addr)
        .await
        .expect("Failed to bind TCP listener");
    axum::serve(listener, app)
        .await
        .expect("Server terminated unexpectedly");
}

#[cfg(test)]
mod tests {
    use super::*;
    use axum::body::Body;
    use http_body_util::BodyExt;
    use tower::ServiceExt;

    fn test_app() -> Router {
        let state = Arc::new(
            AppState::load_from_path(&PathBuf::from("data/kurals.json"))
                .expect("data/kurals.json must exist for tests"),
        );
        build_router(state, PathBuf::from("static"))
    }

    async fn get_json(app: &Router, uri: &str) -> (StatusCode, serde_json::Value) {
        let req = Request::builder().uri(uri).body(Body::empty()).unwrap();
        let resp = app.clone().oneshot(req).await.unwrap();
        let status = resp.status();
        let bytes = resp.into_body().collect().await.unwrap().to_bytes();
        let json: serde_json::Value = serde_json::from_slice(&bytes).unwrap();
        (status, json)
    }

    #[tokio::test]
    async fn health_and_values_work() {
        let app = test_app();
        let (status, body) = get_json(&app, "/api/health").await;
        assert_eq!(status, StatusCode::OK);
        assert_eq!(body["kurals_count"], 1330);
        assert_eq!(body["chapters_count"], 133);

        let (v_status, v_body) = get_json(&app, "/api/values").await;
        assert_eq!(v_status, StatusCode::OK);
        assert_eq!(v_body["books"].as_array().unwrap().len(), 3);
        assert_eq!(v_body["iyals"].as_array().unwrap().len(), 10);
    }

    #[tokio::test]
    async fn kural_endpoints_validate_and_return_data() {
        let app = test_app();

        let (status, k1) = get_json(&app, "/api/kurals/1").await;
        assert_eq!(status, StatusCode::OK);
        assert_eq!(k1["id"], 1);
        assert_eq!(k1["book"], "Virtue");

        let (nf_status, _) = get_json(&app, "/api/kurals/9999").await;
        assert_eq!(nf_status, StatusCode::NOT_FOUND);

        let (bad_status, _) = get_json(&app, "/api/kurals/abc").await;
        assert_eq!(bad_status, StatusCode::BAD_REQUEST);

        let (ch_status, ch_body) = get_json(&app, "/api/kurals?chapter=1").await;
        assert_eq!(ch_status, StatusCode::OK);
        assert_eq!(ch_body["count"], 10);

        let (rand_status, rand_body) = get_json(&app, "/api/kurals/random").await;
        assert_eq!(rand_status, StatusCode::OK);
        assert!(rand_body["id"].as_u64().unwrap() >= 1);
    }

    #[tokio::test]
    async fn search_handles_english_tamil_empty_and_bounds() {
        let app = test_app();

        let (status, en_body) = get_json(&app, "/api/search?q=ALPHABET&limit=5").await;
        assert_eq!(status, StatusCode::OK);
        assert!(en_body["count"].as_u64().unwrap() >= 1);

        let (empty_status, empty_body) = get_json(&app, "/api/search?q=%20%20%20").await;
        assert_eq!(empty_status, StatusCode::OK);
        assert_eq!(empty_body["count"], 0);

        let too_long = "a".repeat(201);
        let (long_status, _) = get_json(&app, &format!("/api/search?q={too_long}")).await;
        assert_eq!(long_status, StatusCode::BAD_REQUEST);

        let (chapters_status, chapters_body) = get_json(&app, "/api/chapters").await;
        assert_eq!(chapters_status, StatusCode::OK);
        assert_eq!(chapters_body["count"], 133);
    }
}
