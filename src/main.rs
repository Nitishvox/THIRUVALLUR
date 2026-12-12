use std::{
    collections::{HashMap, HashSet},
    env, fs,
    net::SocketAddr,
    path::{Path as FsPath, PathBuf},
    sync::Arc,
    time::Instant,
};

use axum::{
    body::Body,
    extract::{Path, Query, Request, State},
    http::{header, StatusCode},
    middleware::{self, Next},
    response::sse::{Event as SseEvent, Sse},
    response::{IntoResponse, Response},
    routing::{get, post},
    Json, Router,
};
use futures_util::{stream::BoxStream, StreamExt};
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
    pub piper_bin: Option<PathBuf>,
    pub piper_model: PathBuf,
    pub piper_config: PathBuf,
    pub piper_voice_name: String,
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

        let piper_bin = env::var("PIPER_BIN")
            .ok()
            .filter(|s| !s.trim().is_empty())
            .map(PathBuf::from);
        let piper_model = PathBuf::from(
            env::var("PIPER_MODEL")
                .ok()
                .filter(|s| !s.trim().is_empty())
                .unwrap_or_else(|| "voice/ta_IN-HemaLatha-medium.onnx".to_string()),
        );
        let piper_config = env::var("PIPER_CONFIG")
            .ok()
            .filter(|s| !s.trim().is_empty())
            .map(PathBuf::from)
            .unwrap_or_else(|| {
                PathBuf::from(format!("{}.json", piper_model.display()))
            });
        let piper_voice_name = env::var("PIPER_TAMIL_VOICE")
            .unwrap_or_else(|_| "ta_IN-HemaLatha-medium".to_string());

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
            piper_bin,
            piper_model,
            piper_config,
            piper_voice_name,
        })
    }

    /// True only when the native Piper binary AND the Tamil female voice files exist.
    pub fn piper_ready(&self) -> bool {
        let bin_ok = self.piper_bin.as_ref().map(|b| b.is_file()).unwrap_or(false);
        bin_ok && self.piper_model.is_file() && self.piper_config.is_file()
    }

    /// Features the browser capability check may rely on. Keep this list honest:
    /// a feature is listed only when this Rust server can really serve it.
    pub fn server_features(&self) -> Vec<String> {
        let mut features: Vec<String> = [
            "health", "kurals", "search", "chapters", "values", "facts",
            "wellbeing", "chat", "chat_stream", "voice_agent", "local_chat",
        ].iter().map(|s| s.to_string()).collect();
        if self.groq_api_key.is_some() {
            features.push("groq_chat".to_string());
        }
        if self.piper_ready() {
            features.push("voice_tts".to_string());
            features.push("piper_tts".to_string());
        }
        // NOTE: "voice_transcribe" is deliberately NOT listed here. WAV
        // transcription (IndicConformer) is a local dev-preview feature; the
        // production server answers 503 and the browser hides those buttons.
        features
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

        // Only treat a number as a Kural ID when it is clearly requested
        // ("kural 621", "குறள் 621", "#621", or a bare number message).
        let lowered = message.to_lowercase();
        let explicit_ids = extract_explicit_kural_ids(&lowered);
        for kid in explicit_ids {
            if seen.insert(kid) {
                if let Some(&idx) = self.kurals_by_id.get(&kid) {
                    selected.push(self.kurals[idx].clone());
                    if selected.len() >= limit {
                        return selected;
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
    features: Vec<String>,
    groq_configured: bool,
    server_tts_available: bool,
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
    #[serde(default, skip_serializing_if = "std::ops::Not::not")]
    stream: bool,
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
        features: state.server_features(),
        groq_configured: state.groq_api_key.is_some(),
        server_tts_available: state.piper_ready(),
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

    // Hard gate: Kurals only when the user explicitly asks for one, or an
    // explicit theme is passed. A plain feeling never gets Kurals.
    let wants_kural = user_wants_kural(&query) || theme.is_some();
    let mut kurals: Vec<Kural> = if !wants_kural {
        Vec::new()
    } else if detected.is_some() || query.is_empty() {
        ids.iter().filter_map(|id| state.kurals_by_id.get(id).map(|&idx| state.kurals[idx].clone())).collect()
    } else {
        state.select_relevant_kurals(&query, 3)
    };

    let bullets_ta = kurals.iter().map(|k| format!("குறள் {} ({}): {} {}", k.id, k.chapter_name_ta, k.tamil_line_1, k.tamil_line_2)).collect::<Vec<_>>().join(" ");
    let bullets_en = kurals.iter().map(|k| format!("- **Kural #{}** (*{}* · {}): {}", k.id, k.chapter_name, k.chapter_name_ta, k.english_text)).collect::<Vec<_>>().join("\n");
    let (tamil_speech, reply) = if kurals.is_empty() {
        (
            "வணக்கம். நீங்கள் சொன்னதைக் கேட்டேன். மனதில் உள்ளதை மெதுவாகச் சொல்லுங்கள். இப்போது எப்படி உணர்கிறீர்கள்?".to_string(),
            "வணக்கம். நீங்கள் சொன்னதைக் கேட்டேன். மனதில் உள்ளதை மெதுவாகச் சொல்லுங்கள். குறள் வேண்டுமானால் கேளுங்கள்.".to_string(),
        )
    } else {
        (
            format!("வணக்கம். நீங்கள் சொன்னதைக் கேட்டேன். {} பற்றி வள்ளுவர் சொல்கிறார்: {} ஒரு சிறிய பயிற்சி: {} இப்போது எப்படி உணர்கிறீர்கள்?", title_ta, bullets_ta, practice_ta),
            format!("### {} · {}\n\n{}\n\n**தமிழ் பயிற்சி (Tamil Practice):** {}\n\n**Practical Step:** {}", title_ta, title_en, bullets_en, practice_ta, practice_en),
        )
    };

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

/// Local template reply: the last rung of the fallback ladder.
/// Used when GROQ_API_KEY is missing or Groq fails, so the user never gets silence.
/// Kural gate: Kurals are given ONLY when the user explicitly asks for one
/// ("kural 305", "give me a kural", the Tamil word for Kural). Feelings,
/// stress, anger and normal talk must never receive a Kural unsolicited.
fn user_wants_kural(message: &str) -> bool {
    if !extract_explicit_kural_ids(&message.to_lowercase()).is_empty() {
        return true;
    }
    let low = message.to_lowercase();
    const WORDS: &[&str] = &[
        "kural", "kurals", "thirukkural", "couplet", "valluvar says",
        "\u{0B95}\u{0BC1}\u{0BB1}\u{0BB3}\u{0BCD}",
        "\u{0BA4}\u{0BBF}\u{0BB0}\u{0BC1}\u{0B95}\u{0BCD}\u{0B95}\u{0BC1}\u{0BB1}\u{0BB3}\u{0BCD}",
        "\u{0BB5}\u{0BB3}\u{0BCD}\u{0BB3}\u{0BC1}\u{0BB5}\u{0BB0}\u{0BCD}",
    ];
    WORDS.iter().any(|w| low.contains(w))
}

fn local_chat_reply_text(message: &str, kurals: &[Kural]) -> String {
    // Greeting / small talk (same rule as the Python preview).
    if AppState::is_casual_message(message) {
        return "Vanakkam! \u{0BB5}\u{0BA3}\u{0B83}\u{0B95}\u{0BCD}\u{0B95}\u{0BAE}\u{0BCD}! How can I help you today?\n\nYou can ask about stress, anger, health, gratitude, friendship, or any Kural number from 1 to 1330.".to_string();
    }
    if kurals.is_empty() && !user_wants_kural(message) {
        // Normal talk: listen first. No Kural, no heading, no practice framing.
        let has_tamil = message.chars().any(|c| ('\u{0B80}'..='\u{0BFF}').contains(&c));
        return if has_tamil {
            "\u{0BA8}\u{0BC0}\u{0B99}\u{0BCD}\u{0B95}\u{0BB3}\u{0BCD} \u{0B9A}\u{0BC6}\u{0BBE}\u{0BA9}\u{0BCD}\u{0BA9}\u{0BA4}\u{0BC8} \u{0B95}\u{0BC7}\u{0B9F}\u{0BCD}\u{0B9F}\u{0BC7}\u{0BA9}\u{0BCD}. \u{0B85}\u{0BA4}\u{0BC1} \u{0B89}\u{0B99}\u{0BCD}\u{0B95}\u{0BB3}\u{0BCD} \u{0BAE}\u{0BA9}\u{0BA4}\u{0BBF}\u{0BB2}\u{0BCD} \u{0B87}\u{0BB0}\u{0BC1}\u{0B95}\u{0BCD}\u{0B95}\u{0BBF}\u{0BB1}\u{0BA4}\u{0BC1}. \u{0B85}\u{0BA4}\u{0BC8} \u{0BAA}\u{0BB1}\u{0BCD}\u{0BB1}\u{0BBF} \u{0B87}\u{0BA9}\u{0BCD}\u{0BA9}\u{0BC1}\u{0BAE}\u{0BCD} \u{0B9A}\u{0BC6}\u{0BBE}\u{0BB2}\u{0BCD}\u{0BB2} \u{0BAE}\u{0BC1}\u{0B9F}\u{0BBF}\u{0BAF}\u{0BC1}\u{0BAE}\u{0BBE}? \u{0B95}\u{0BC1}\u{0BB1}\u{0BB3}\u{0BCD} \u{0BB5}\u{0BC7}\u{0BA3}\u{0BCD}\u{0B9F}\u{0BC1}\u{0BAE}\u{0BCD} \u{0BB5}\u{0BBF}\u{0BA9}\u{0BCD}\u{0BB0}\u{0BBE}\u{0BB2}\u{0BCD} \u{0B95}\u{0BC7}\u{0BB3}\u{0BCD}\u{0B95}\u{0BBE}\u{0BB3}\u{0B99}\u{0BCD}\u{0B95}\u{0BB3}\u{0BCD}.".to_string()
        } else {
            "I hear you. It is on your mind. Can you tell me more about that? If you want a Kural, just ask for one.".to_string()
        };
    }
    if kurals.is_empty() {
        return "I could not find a Kural that matches that question.\n\nPlease try different words \u{2014} for example anger, stress, health, gratitude, friendship, leadership \u{2014} or ask for a specific Kural number from 1 to 1330. If you only want to talk, tell me what is on your mind \u{2014} I will listen, and give a Kural only when you ask for one.".to_string();
    }
    let lead = &kurals[0];
    let mut out = format!(
        "Based on Kural #{} ({} \u{00B7} {}):\n{}",
        lead.id, lead.chapter_name, lead.chapter_name_ta, lead.english_text
    );
    if kurals.len() > 1 {
        out.push_str("\n\nRelated Kurals:");
        for k in &kurals[1..] {
            out.push_str(&format!(
                "\n- **Kural #{}** (*{}* \u{00B7} {}): {}",
                k.id, k.chapter_name, k.chapter_name_ta, k.english_text
            ));
        }
    }
    out.push_str("\n\nTakeaway: read the Kural above once slowly, then choose one small action from it today. Tap \u{25B6} on the card to hear the Tamil recitation.");
    out
}

fn chat_system_prompt(kurals: &[Kural]) -> String {
    if kurals.is_empty() {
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
            3. Keep formatting clean (short paragraphs and simple bullets, no markdown tables).\n\
            4. Reply in the same language the user used (Tamil script if they wrote Tamil, English if they wrote English).\n\n\
            Verified Kurals:\n{}",
            context_blocks.join("\n\n---\n\n")
        )
    }
}

fn build_chat_messages(
    kurals: &[Kural],
    history: &[ChatHistoryItem],
    message: &str,
) -> Vec<GroqMessage> {
    let mut messages = vec![GroqMessage {
        role: "system".to_string(),
        content: chat_system_prompt(kurals),
    }];
    let start_idx = history.len().saturating_sub(6);
    for turn in &history[start_idx..] {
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
        content: message.to_string(),
    });
    messages
}

/// One non-streaming Groq call via reqwest. Returns None on ANY failure so the
/// caller can fall back to the local template reply (never a hidden crash).
async fn groq_chat_once(state: &AppState, messages: Vec<GroqMessage>) -> Option<String> {
    let api_key = state.groq_api_key.as_ref()?;
    let payload = GroqChatPayload {
        model: state.groq_chat_model.clone(),
        messages,
        max_tokens: 1400,
        temperature: 0.4,
        stream: false,
    };
    let resp = state
        .http_client
        .post("https://api.groq.com/openai/v1/chat/completions")
        .bearer_auth(api_key)
        .json(&payload)
        .send()
        .await
        .ok()?;
    if !resp.status().is_success() {
        eprintln!("Groq chat returned HTTP {}; falling back to local reply", resp.status());
        return None;
    }
    let body: GroqChatResponse = resp.json().await.ok()?;
    body.choices
        .into_iter()
        .next()
        .and_then(|c| c.message.content)
        .map(|s| s.trim().to_string())
        .filter(|s| !s.is_empty())
}

fn validate_chat_message(message: &str) -> Result<(), ApiError> {
    if message.is_empty() {
        return Err(ApiError::bad_request("Please enter a question."));
    }
    if message.chars().count() > MAX_CHAT_MESSAGE_CHARS {
        return Err(ApiError::bad_request(format!(
            "Message exceeds maximum length of {MAX_CHAT_MESSAGE_CHARS} characters."
        )));
    }
    Ok(())
}

async fn chat_with_kural(
    State(state): State<Arc<AppState>>,
    Json(req): Json<ChatRequest>,
) -> Result<Json<ChatResponse>, ApiError> {
    let message = req.message.trim().to_string();
    validate_chat_message(&message)?;
    let kurals = if user_wants_kural(&message) {
        state.select_relevant_kurals(&message, 3)
    } else {
        Vec::new()
    };

    // Fallback ladder: Groq (when configured) -> local template reply.
    // A Groq failure must never surface as silence or a 502 to the browser.
    if state.groq_api_key.is_some() {
        let messages = build_chat_messages(&kurals, &req.history, &message);
        if let Some(reply_text) = groq_chat_once(&state, messages).await {
            return Ok(Json(ChatResponse {
                reply: reply_text,
                kurals,
                model: state.groq_chat_model.clone(),
            }));
        }
        eprintln!("Groq chat failed; serving local template reply instead");
    }
    Ok(Json(ChatResponse {
        reply: local_chat_reply_text(&message, &kurals),
        kurals,
        model: "local-open-corpus".to_string(),
    }))
}

type SseStream = BoxStream<'static, Result<SseEvent, std::convert::Infallible>>;

fn sse_json(value: serde_json::Value) -> Result<SseEvent, std::convert::Infallible> {
    Ok(SseEvent::default().data(serde_json::to_string(&value).unwrap_or_default()))
}

/// Stream a local template reply word-by-word (same SSE contract as Groq streaming).
fn local_chat_stream(reply: String, kurals: Vec<Kural>, model: String) -> SseStream {
    let tokens: Vec<String> = reply
        .split_whitespace()
        .map(|w| format!("{w} "))
        .collect();
    futures_util::stream::unfold(
        (0usize, tokens, reply, kurals, model, false),
        |(idx, tokens, full, kurals, model, done)| async move {
            if done {
                return None;
            }
            if idx < tokens.len() {
                let delta = tokens[idx].clone();
                Some((
                    sse_json(serde_json::json!({ "delta": delta })),
                    (idx + 1, tokens, full, kurals, model, false),
                ))
            } else {
                Some((
                    sse_json(serde_json::json!({
                        "done": true, "reply": full, "kurals": kurals, "model": model
                    })),
                    (idx, tokens, full, kurals, model, true),
                ))
            }
        },
    )
    .boxed()
}

#[derive(Debug, Deserialize)]
struct GroqStreamDelta {
    #[serde(default)]
    content: Option<String>,
}

#[derive(Debug, Deserialize)]
struct GroqStreamChoice {
    #[serde(default)]
    delta: Option<GroqStreamDelta>,
}

#[derive(Debug, Deserialize)]
struct GroqStreamChunk {
    #[serde(default)]
    choices: Vec<GroqStreamChoice>,
}

/// Stream Groq deltas through as SSE. On EOF/[DONE] emit the final done event.
fn groq_chat_stream(
    resp: reqwest::Response,
    kurals: Vec<Kural>,
    model: String,
) -> SseStream {
    let byte_stream = Box::pin(resp.bytes_stream())
        as std::pin::Pin<Box<dyn futures_util::Stream<Item = Result<reqwest::Bytes, reqwest::Error>> + Send>>;
    futures_util::stream::unfold(
        (byte_stream, String::new(), String::new(), kurals, model, false),
        |(mut stream, mut buffer, mut full, kurals, model, done)| async move {
            if done {
                return None;
            }
            loop {
                // Extract any complete data: lines already buffered.
                let mut found_delta: Option<String> = None;
                while let Some(nl) = buffer.find('\n') {
                    let line: String = buffer.drain(..=nl).collect();
                    let line = line.trim();
                    let Some(data) = line.strip_prefix("data:") else { continue };
                    let data = data.trim();
                    if data == "[DONE]" {
                        let event = sse_json(serde_json::json!({
                            "done": true, "reply": full.trim(), "kurals": kurals, "model": model
                        }));
                        return Some((event, (stream, buffer, full, kurals, model, true)));
                    }
                    if let Ok(chunk) = serde_json::from_str::<GroqStreamChunk>(data) {
                        if let Some(content) = chunk
                            .choices
                            .into_iter()
                            .next()
                            .and_then(|c| c.delta)
                            .and_then(|d| d.content)
                            .filter(|s| !s.is_empty())
                        {
                            full.push_str(&content);
                            found_delta = Some(content);
                            break;
                        }
                    }
                }
                if let Some(delta) = found_delta {
                    return Some((
                        sse_json(serde_json::json!({ "delta": delta })),
                        (stream, buffer, full, kurals, model, false),
                    ));
                }
                match stream.next().await {
                    Some(Ok(bytes)) => {
                        buffer.push_str(&String::from_utf8_lossy(&bytes));
                    }
                    _ => {
                        // EOF (or stream error): finish with the accumulated text,
                        // or a grounded/local fallback if Groq sent nothing.
                        let final_text = if full.trim().is_empty() {
                            if let Some(first) = kurals.first() {
                                format!(
                                    "Based on Kural #{} ({}): {}",
                                    first.id, first.chapter_name, first.english_text
                                )
                            } else {
                                "Vanakkam! Ask me about any life topic or Kural number (1-1330), and I will share relevant Kurals and their meaning.".to_string()
                            }
                        } else {
                            full.trim().to_string()
                        };
                        let event = sse_json(serde_json::json!({
                            "done": true, "reply": final_text, "kurals": kurals, "model": model
                        }));
                        return Some((event, (stream, buffer, full, kurals, model, true)));
                    }
                }
            }
        },
    )
    .boxed()
}

/// POST /api/chat/stream — SSE streaming chat (same contract as dev_preview.py):
/// `data: {"delta": "..."}` chunks, then `data: {"done": true, "reply": ..., "kurals": [...], "model": ...}`.
async fn chat_stream(
    State(state): State<Arc<AppState>>,
    Json(req): Json<ChatRequest>,
) -> Result<Sse<SseStream>, ApiError> {
    use std::time::Duration;
    let message = req.message.trim().to_string();
    validate_chat_message(&message)?;
    let kurals = if user_wants_kural(&message) {
        state.select_relevant_kurals(&message, 3)
    } else {
        Vec::new()
    };

    // Fallback ladder: no key / Groq unreachable / Groq error -> local template stream.
    let Some(api_key) = state.groq_api_key.clone() else {
        let reply = local_chat_reply_text(&message, &kurals);
        return Ok(Sse::new(local_chat_stream(reply, kurals, "local-open-corpus".to_string()))
            .keep_alive(axum::response::sse::KeepAlive::new().interval(Duration::from_secs(15)).text("keep-alive")));
    };

    let payload = GroqChatPayload {
        model: state.groq_chat_model.clone(),
        messages: build_chat_messages(&kurals, &req.history, &message),
        max_tokens: 1400,
        temperature: 0.4,
        stream: true,
    };
    let send_result = state
        .http_client
        .post("https://api.groq.com/openai/v1/chat/completions")
        .bearer_auth(&api_key)
        .json(&payload)
        .send()
        .await;

    match send_result {
        Ok(resp) if resp.status().is_success() => Ok(Sse::new(groq_chat_stream(
            resp,
            kurals,
            state.groq_chat_model.clone(),
        ))
        .keep_alive(axum::response::sse::KeepAlive::new().interval(Duration::from_secs(15)).text("keep-alive"))),
        Ok(resp) => {
            eprintln!("Groq streaming chat returned HTTP {}; serving local reply", resp.status());
            let reply = local_chat_reply_text(&message, &kurals);
            Ok(Sse::new(local_chat_stream(reply, kurals, "local-open-corpus".to_string()))
                .keep_alive(axum::response::sse::KeepAlive::new().interval(Duration::from_secs(15)).text("keep-alive")))
        }
        Err(err) => {
            eprintln!("Groq streaming chat unreachable ({err}); serving local reply");
            let reply = local_chat_reply_text(&message, &kurals);
            Ok(Sse::new(local_chat_stream(reply, kurals, "local-open-corpus".to_string()))
                .keep_alive(axum::response::sse::KeepAlive::new().interval(Duration::from_secs(15)).text("keep-alive")))
        }
    }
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

/// Turn a chat-style reply into natural speech: no markdown, emoji, or long paragraphs.
/// Find explicitly requested Kural numbers in Tamil or English phrasing.
fn extract_explicit_kural_ids(lowered: &str) -> Vec<u16> {
    let mut ids: Vec<u16> = Vec::new();
    let markers = ["kural", "குறள்", "number", "#"];
    let bytes: Vec<char> = lowered.chars().collect();
    let mut i = 0;
    while i < bytes.len() {
        if bytes[i].is_ascii_digit() {
            let start = i;
            while i < bytes.len() && bytes[i].is_ascii_digit() {
                i += 1;
            }
            let digits: String = bytes[start..i].iter().collect();
            if let Ok(kid) = digits.parse::<u16>() {
                if (1..=1330).contains(&kid) {
                    let before: String = bytes[..start].iter().collect();
                    let trimmed = before.trim_end();
                    let hinted = trimmed.ends_with('#')
                        || markers
                            .iter()
                            .any(|m| trimmed.to_lowercase().ends_with(m));
                    let bare = trimmed.is_empty();
                    if (hinted || bare) && !ids.contains(&kid) {
                        ids.push(kid);
                    }
                }
            }
            continue;
        }
        i += 1;
    }
    ids
}

fn clean_voice_text(text: &str, max_chars: usize) -> String {
    let mut out = String::with_capacity(text.len());
    for ch in text.chars() {
        match ch {
            '*' | '#' | '`' | '>' | '|' | '_' => out.push(' '),
            '\n' | '\r' | '\t' => out.push(' '),
            '—' | '–' => out.push_str(", "),
            _ => out.push(ch),
        }
    }
    let mut spoken = out.split_whitespace().collect::<Vec<_>>().join(" ");
    if spoken.chars().count() > max_chars {
        spoken = spoken.chars().take(max_chars).collect::<String>();
        if let Some(cut) = spoken.rfind(' ') {
            spoken.truncate(cut);
        }
        let trimmed = spoken
            .trim_end_matches(|c: char| c == ',' || c == ';' || c == ':')
            .to_string();
        spoken = format!("{trimmed}.");
    }
    spoken
}

/// Strip Latin letters and digits so the Tamil-only voice never reads broken English.
fn tamil_only_text(text: &str) -> String {
    let mut out = String::with_capacity(text.len());
    for ch in text.chars() {
        if ch.is_ascii_alphanumeric() {
            out.push(' ');
        } else {
            out.push(ch);
        }
    }
    out.split_whitespace().collect::<Vec<_>>().join(" ")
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

    let raw_lang = req.language.trim().to_lowercase();
    let is_bilingual = raw_lang.starts_with("bi") || raw_lang == "auto";
    let is_en_input = !message.chars().any(|c| ('\u{0B80}'..='\u{0BFF}').contains(&c))
        && message.chars().any(|c| c.is_ascii_alphabetic());
    let lang = if raw_lang.starts_with("en") || (is_bilingual && is_en_input) {
        "en"
    } else {
        "ta"
    };
    let spoken_lang = if lang == "en" { "en-IN" } else { "ta-IN" };
    let is_casual = AppState::is_casual_message(&message);
    // Hard gate: Kurals only on explicit request. No request -> no Kural,
    // and never a fallback Kural 621.
    let wants_kural = user_wants_kural(&message);
    let kurals = if is_casual || !wants_kural {
        Vec::new()
    } else {
        state.select_relevant_kurals(&message, 2)
    };

    let local_ta = if kurals.is_empty() {
        "வணக்கம்! நான் கேட்கிறேன். இன்று எப்படி இருக்கிறீர்கள்? மனதில் உள்ளதை மெதுவாகச் சொல்லுங்கள்.".to_string()
    } else {
        let k0 = &kurals[0];
        format!(
            "நான் கேட்கிறேன். {} அதிகாரத்தில் திருவள்ளுவர் சொல்கிறார்: {} {}. இன்று ஒரு சிறு முயற்சியாக இதைச் செய்து பாருங்கள். இப்போது எப்படி உணர்கிறீர்கள்?",
            k0.chapter_name_ta,
            k0.tamil_line_1.trim(),
            k0.tamil_line_2.trim_end_matches('.')
        )
    };
    let local_en = if kurals.is_empty() {
        "Vanakkam! I am listening. How are you feeling today? Take your time and share what is on your mind.".to_string()
    } else {
        let k0 = &kurals[0];
        format!(
            "I hear you. Kural {} in {} says: {} Take one small step with it today. What feels most alive for you right now?",
            k0.id,
            k0.chapter_name,
            k0.english_text.trim_end_matches('.')
        )
    };
    let local_spoken = if lang == "en" { local_en.clone() } else { local_ta.clone() };

    if let Some(api_key) = state.groq_api_key.as_ref() {
        let lang_hint = if lang == "en" {
            "Speak warm, natural English. Keep any Tamil couplet in its English meaning."
        } else {
            "Speak natural, everyday spoken Tamil (தமிழ்). Avoid literary Tamil and unnecessary English words."
        };
        let context_blocks: Vec<String> = kurals
            .iter()
            .map(|k| format!("Kural #{} ({} / {}): {} {} — {}", k.id, k.chapter_name_ta, k.chapter_name, k.tamil_line_1, k.tamil_line_2, k.english_text))
            .collect();
        let system_prompt = format!(
            "You are Thiruvalluvar Live Voice Agent, a warm, unhurried well-being companion grounded strictly in the Thirukkural.\n\
            - {lang_hint}\n\
            - Reply in 2 to 3 short sentences (about 50 words) that sound natural when read aloud.\n\
            - STRICT KURAL GATE: give a Kural ONLY if the user explicitly asks for one (says kural/Kural number/Tamil word for Kural). Otherwise give NO Kural at all \u{2014} no number, no couplet, no meaning.\n\
            - End with one gentle, open question that invites the user to keep talking.\n\
            - Write for the ear: no markdown, bullets, headings, emojis, or hash signs.\n\
            - If the user sounds distressed, lead with empathy, encourage them to talk to someone they trust, and never present yourself as a doctor or emergency service.\n\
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
            max_tokens: 512,
            temperature: 0.55,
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
                        let clean = clean_voice_text(txt.trim(), 700);
                        // The pure-Tamil track strips Latin words; spoken_bilingual preserves mixed Tamil+English
                        // so the browser's bilingual segmenter speaks each language with its native female voice.
                        let clean_ta = if lang == "en" { clean.clone() } else { tamil_only_text(&clean) };
                        if !clean.is_empty() {
                            return Ok(Json(serde_json::json!({
                                "reply": clean_voice_text(txt.trim(), 1800),
                                "spoken_reply": if lang == "en" || is_bilingual { clean.clone() } else { clean_ta.clone() },
                                "spoken_bilingual": clean,
                                "spoken_lang": spoken_lang,
                                "spoken_tracks": {
                                    "ta": clean_ta,
                                    "en": if lang == "en" { clean } else { String::new() }
                                },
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
        "spoken_bilingual": local_spoken,
        "spoken_lang": spoken_lang,
        "spoken_tracks": {
            "ta": local_ta,
            "en": local_en
        },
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


#[derive(Debug, Deserialize)]
struct TtsRequest {
    text: String,
    #[serde(default)]
    #[allow(dead_code)]
    engine: Option<String>,
}

/// GET /api/voice/tts/status — report the server-side Tamil female voice readiness.
async fn voice_tts_status(
    State(state): State<Arc<AppState>>,
) -> Json<serde_json::Value> {
    Json(serde_json::json!({
        "female_only": true,
        "language": "ta",
        "engine_order": ["piper"],
        "piper": {
            "installed": state.piper_ready(),
            "binary": state.piper_bin.as_ref().map(|b| b.display().to_string()),
            "voice": state.piper_voice_name,
            "source": "Jeyaram-K/piper-tamil-voices (Apache-2.0) — HemaLatha female Tamil voice",
            "model_downloaded": state.piper_model.is_file() && state.piper_config.is_file(),
        },
        "indic_parler": {
            "installed": false,
            "voice": "Jaya (dev-preview only, not in the Rust production server)",
        },
        "browser_fallback": "Female ta-IN browser voice",
    }))
}

/// POST /api/voice/tts — server-side fallback voice.
/// Runs the native Piper binary as a subprocess (no Python in the container):
///   piper --model <onnx> --config <onnx.json> --output_file <tmp.wav>  (text on stdin)
/// If the binary/voice files are absent this returns 503 and the browser uses
/// its free built-in Tamil female voice instead.
async fn voice_tts(
    State(state): State<Arc<AppState>>,
    Json(req): Json<TtsRequest>,
) -> Result<Response, ApiError> {
    use std::process::Stdio;
    use std::time::Duration;
    use tokio::io::AsyncWriteExt;

    let cleaned = clean_voice_text(req.text.trim(), 1200);
    let spoken = if cleaned.chars().any(|c| ('\u{0B80}'..='\u{0BFF}').contains(&c)) {
        tamil_only_text(&cleaned)
    } else {
        cleaned
    };
    if spoken.trim().is_empty() {
        return Err(ApiError::bad_request("Provide text to speak."));
    }
    if req.text.trim().chars().count() > 1200 {
        return Err(ApiError::bad_request("Text exceeds 1200 characters."));
    }
    let Some(piper_bin) = state.piper_bin.clone() else {
        return Err(ApiError::service_unavailable(
            "Server Tamil female voice is not installed on this server (PIPER_BIN unset). Use the browser voice.",
        ));
    };
    if !state.piper_ready() {
        return Err(ApiError::service_unavailable(
            "Server Tamil female voice files are not installed (Piper binary or ta_IN-HemaLatha-medium voice missing). Use the browser voice.",
        ));
    }

    static COUNTER: std::sync::atomic::AtomicUsize = std::sync::atomic::AtomicUsize::new(0);
    let n = COUNTER.fetch_add(1, std::sync::atomic::Ordering::SeqCst);
    let stamp = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map(|d| d.as_nanos())
        .unwrap_or(0);
    let out_path = std::env::temp_dir().join(format!(
        "thirukkural-tts-{}-{stamp}-{n}.wav",
        std::process::id()
    ));

    let mut child = tokio::process::Command::new(&piper_bin)
        .arg("--model")
        .arg(&state.piper_model)
        .arg("--config")
        .arg(&state.piper_config)
        .arg("--output_file")
        .arg(&out_path)
        .stdin(Stdio::piped())
        .stdout(Stdio::null())
        .stderr(Stdio::piped())
        .spawn()
        .map_err(|_| ApiError::service_unavailable("Could not start the Piper TTS binary."))?;

    if let Some(mut stdin) = child.stdin.take() {
        let _ = stdin.write_all(spoken.as_bytes()).await;
        let _ = stdin.write_all(b"\n").await;
        let _ = stdin.flush().await;
    }

    let status = tokio::time::timeout(Duration::from_secs(60), child.wait()).await;
    let ok = matches!(status, Ok(Ok(st)) if st.success());
    if !ok {
        let _ = tokio::fs::remove_file(&out_path).await;
        return Err(ApiError::service_unavailable(
            "Tamil female TTS synthesis failed.",
        ));
    }

    let bytes = tokio::fs::read(&out_path).await.map_err(|_| {
        ApiError::service_unavailable("Tamil female TTS produced no audio.")
    })?;
    let _ = tokio::fs::remove_file(&out_path).await;
    if bytes.is_empty() {
        return Err(ApiError::service_unavailable(
            "Tamil female TTS produced empty audio.",
        ));
    }

    let engine = format!("piper:{}", state.piper_voice_name);
    Response::builder()
        .status(StatusCode::OK)
        .header(header::CONTENT_TYPE, "audio/wav")
        .header("X-TTS-Engine", engine)
        .header("X-TTS-Voice", "female")
        .header(header::CACHE_CONTROL, "no-store")
        .body(Body::from(bytes))
        .map_err(|_| ApiError::service_unavailable("Could not build TTS audio response."))
}

/// POST /api/voice/transcribe — WAV transcription (IndicConformer).
/// This is a LOCAL dev-preview feature only. The Rust production server has no
/// torch/IndicConformer model, so it answers an honest 503; the browser
/// capability check hides the WAV record/upload buttons when "voice_transcribe"
/// is absent from /api/health features, and the live browser voice (Web Speech
/// API) remains the primary ASR path.
async fn voice_transcribe_unavailable() -> Result<Json<serde_json::Value>, ApiError> {
    Err(ApiError::service_unavailable(
        "Server WAV transcription is not available on the production server. Use 'Start Live Voice Conversation' (browser voice) instead.",
    ))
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
        .route("/voice/tts", post(voice_tts))
        .route("/voice/tts/status", get(voice_tts_status))
        .route("/voice/transcribe", post(voice_transcribe_unavailable))
        .route("/chat", post(chat_with_kural))
        .route("/chat/stream", post(chat_stream))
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
