(function () {
  "use strict";

  const DEBOUNCE_MS = 250;
  const FAV_STORAGE_KEY = "thirukkural_favorites_v1";
  const JOURNAL_STORAGE_KEY = "thirukkural_wellbeing_journal_v1";

  const navOverview = document.getElementById("nav-overview");
  const navHome = document.getElementById("nav-home");
  const navWellbeing = document.getElementById("nav-wellbeing");
  const navFacts = document.getElementById("nav-facts");
  const navChapters = document.getElementById("nav-chapters");
  const navChat = document.getElementById("nav-chat");
  const themeBtn = document.getElementById("themeBtn");

  const viewOverview = document.getElementById("view-overview");
  const viewHome = document.getElementById("view-home");
  const viewWellbeing = document.getElementById("view-wellbeing");
  const viewFacts = document.getElementById("view-facts");
  const viewChapters = document.getElementById("view-chapters");
  const viewChat = document.getElementById("view-chat");

  const heroGoVoice = document.getElementById("hero-go-voice");
  const heroGoReader = document.getElementById("hero-go-reader");
  const heroGoFacts = document.getElementById("hero-go-facts");
  const overviewFeaturedKural = document.getElementById("overview-featured-kural");
  const overviewShuffleBtn = document.getElementById("overview-shuffle-btn");

  const searchForm = document.getElementById("search-form");
  const searchInput = document.getElementById("search-input");
  const clearSearchBtn = document.getElementById("clear-search-btn");
  const chapterSelect = document.getElementById("chapter-select");
  const randomBtn = document.getElementById("random-btn");

  const bookFilter = document.getElementById("book-filter");
  const artifactSelect = document.getElementById("artifact-select");
  const shuffleArtifactBtn = document.getElementById("shuffle-artifact-btn");
  const jumpIdInput = document.getElementById("jump-id-input");
  const jumpIdBtn = document.getElementById("jump-id-btn");
  const dailyBtn = document.getElementById("daily-btn");
  const favoritesBtn = document.getElementById("favorites-btn");
  const favCountEl = document.getElementById("fav-count");

  const resultsMeta = document.getElementById("results-meta");
  const statusBanner = document.getElementById("status-banner");
  const statusMessage = document.getElementById("status-message");
  const retryBtn = document.getElementById("retry-btn");
  const resultsList = document.getElementById("results-list");

  const chaptersStatus = document.getElementById("chapters-status");
  const chaptersStatusMessage = document.getElementById("chapters-status-message");
  const chaptersGrouped = document.getElementById("chapters-grouped");

  const chatMessages = document.getElementById("chat-messages");
  const chatForm = document.getElementById("chat-form");
  const chatInput = document.getElementById("chat-input");
  const chatSendBtn = document.getElementById("chat-send-btn");
  const clearChatBtn = document.getElementById("clear-chat-btn");
  const promptChips = document.querySelectorAll("#chat-prompts .prompt-chip");

  /* Live Well-being Voice Agent elements */
  const wbLangSelect = document.getElementById("wb-lang-select");
  const wbAutoLoop = document.getElementById("wb-auto-loop");
  const voiceOrbContainer = document.getElementById("voice-orb-container");
  const wbLiveSessionBtn = document.getElementById("wb-live-session-btn");
  const wbWavRecBtn = document.getElementById("wb-wav-rec-btn");
  const wbWavFile = document.getElementById("wb-wav-file");
  const wbStopSpeakBtn = document.getElementById("wb-stop-speak-btn");
  const wbClearVoiceBtn = document.getElementById("wb-clear-voice-btn");
  const wbVoiceStatus = document.getElementById("wb-voice-status");
  const voiceThread = document.getElementById("voice-thread");
  const wellbeingForm = document.getElementById("wellbeing-form");
  const wellbeingInput = document.getElementById("wellbeing-input");
  const wbSubmitBtn = document.getElementById("wb-submit-btn");
  const wellbeingChips = document.querySelectorAll(".wellbeing-chip");
  const wbSaveJournalBtn = document.getElementById("wb-save-journal-btn");
  const breathRing = document.getElementById("breath-ring");
  const breathCount = document.getElementById("breath-count");
  const breathPhase = document.getElementById("breath-phase");
  const breathToggleBtn = document.getElementById("breath-toggle-btn");
  const wbJournalList = document.getElementById("wb-journal-list");
  const wbExportJournalBtn = document.getElementById("wb-export-journal-btn");

  const factsDashboard = document.getElementById("facts-dashboard");

  let debounceTimer = null;
  let lastAction = null;
  let chaptersCache = null;
  let factsCache = null;
  let chatHistory = [];
  let voiceHistory = [];
  let currentArtifactStyle = "plank";
  let overviewStyle = "stele";
  let overviewKural = null;
  let lastRenderedKurals = [];
  let lastRenderedSummary = "";
  let lastRenderedCardOptions = null;
  let lastWellbeingResult = null;
  let favoriteIds = loadStoredArray(FAV_STORAGE_KEY);
  let journalEntries = loadStoredArray(JOURNAL_STORAGE_KEY);

  function loadStoredArray(key) {
    try {
      const raw = localStorage.getItem(key);
      const parsed = raw ? JSON.parse(raw) : [];
      return Array.isArray(parsed) ? parsed : [];
    } catch (_) {
      return [];
    }
  }

  function saveStoredArray(key, arr) {
    try {
      localStorage.setItem(key, JSON.stringify(arr));
    } catch (_) {
      // Ignore storage quota errors
    }
  }

  function updateFavCount() {
    if (favCountEl) {
      favCountEl.textContent = String(favoriteIds.length);
    }
  }
  updateFavCount();

  /* Dark / Light Theme Toggle */
  themeBtn.addEventListener("click", function () {
    const root = document.documentElement;
    const nextTheme = root.dataset.theme === "dark" ? "light" : "dark";
    root.dataset.theme = nextTheme;
    themeBtn.textContent = nextTheme === "dark" ? "☀ Light" : "☾ Dark";
  });

  function setActiveView(view) {
    const views = {
      overview: [viewOverview, navOverview],
      home: [viewHome, navHome],
      wellbeing: [viewWellbeing, navWellbeing],
      facts: [viewFacts, navFacts],
      chapters: [viewChapters, navChapters],
      chat: [viewChat, navChat],
    };

    Object.keys(views).forEach(function (k) {
      const active = k === view;
      views[k][0].hidden = !active;
      views[k][1].classList.toggle("is-active", active);
      views[k][1].setAttribute("aria-pressed", String(active));
    });

    if (view === "chat") {
      chatInput.focus();
    } else if (view === "wellbeing") {
      wellbeingInput.focus();
    }
  }

  function showStatus(message, options) {
    const opts = options || {};
    statusMessage.textContent = message;
    statusBanner.classList.toggle("is-error", Boolean(opts.isError));
    statusBanner.hidden = false;
    retryBtn.hidden = !opts.allowRetry;
    resultsList.setAttribute("aria-busy", String(Boolean(opts.loading)));
  }

  function hideStatus() {
    statusBanner.hidden = true;
    statusBanner.classList.remove("is-error");
    retryBtn.hidden = true;
    resultsList.setAttribute("aria-busy", "false");
  }

  function clearResults() {
    while (resultsList.firstChild) {
      resultsList.removeChild(resultsList.firstChild);
    }
  }

  function speakTamilText(text) {
    try {
      if (!("speechSynthesis" in window)) {
        return;
      }
      const u = new SpeechSynthesisUtterance(text);
      u.lang = "ta-IN";
      u.rate = 0.92;
      window.speechSynthesis.cancel();
      window.speechSynthesis.speak(u);
    } catch (_) {
      // Ignore browser TTS availability errors
    }
  }

  function speakTamilKural(kural) {
    speakTamilText(kural.tamil_line_1 + " " + kural.tamil_line_2);
  }

  function toggleFavorite(kuralId) {
    const idx = favoriteIds.indexOf(kuralId);
    if (idx >= 0) {
      favoriteIds.splice(idx, 1);
    } else {
      favoriteIds.push(kuralId);
    }
    saveStoredArray(FAV_STORAGE_KEY, favoriteIds);
    updateFavCount();
    return idx < 0;
  }

  function createKuralCard(kural, navOptions) {
    const opts = navOptions || {};
    const styleChoice = opts.artifactStyle || currentArtifactStyle;
    const resolvedStyle = styleChoice === "random"
      ? window.KuralArtifacts.pickRandomArtifactStyle()
      : styleChoice;
    const styleMeta = window.KuralArtifacts.getStyleMeta(resolvedStyle);

    const article = document.createElement("article");
    article.className = "kural-card";

    const topRow = document.createElement("div");
    topRow.className = "top-row";

    const metaLeft = document.createElement("span");
    metaLeft.className = "kural-no";
    metaLeft.textContent = kural.book_ta + " · குறள் " + kural.id + " / 1330";

    const metaRight = document.createElement("span");
    metaRight.textContent = kural.book + " · " + kural.iyal_name + " · " + styleMeta.label_ta;

    topRow.appendChild(metaLeft);
    topRow.appendChild(metaRight);

    const sectionTitle = document.createElement("h3");
    sectionTitle.className = "kural-section-heading";
    sectionTitle.textContent = kural.chapter_number + ". " + kural.chapter_name_ta;

    const stage = document.createElement("div");
    stage.className = "stage";

    if (opts.showStepNav) {
      const prevBtn = document.createElement("button");
      prevBtn.type = "button";
      prevBtn.className = "stage-nav-btn";
      prevBtn.setAttribute("aria-label", "Previous Kural");
      prevBtn.textContent = "←";
      prevBtn.disabled = kural.id <= 1;
      prevBtn.addEventListener("click", function () {
        if (kural.id > 1) {
          loadKuralById(kural.id - 1);
        }
      });
      stage.appendChild(prevBtn);
    }

    stage.appendChild(window.KuralArtifacts.renderKuralArtifact(kural, resolvedStyle));

    if (opts.showStepNav) {
      const nextBtn = document.createElement("button");
      nextBtn.type = "button";
      nextBtn.className = "stage-nav-btn";
      nextBtn.setAttribute("aria-label", "Next Kural");
      nextBtn.textContent = "→";
      nextBtn.disabled = kural.id >= 1330;
      nextBtn.addEventListener("click", function () {
        if (kural.id < 1330) {
          loadKuralById(kural.id + 1);
        }
      });
      stage.appendChild(nextBtn);
    }

    const meaning = document.createElement("p");
    meaning.className = "meaning";
    meaning.setAttribute("lang", "en");
    meaning.textContent = kural.english_text;

    const translator = document.createElement("p");
    translator.className = "translator";
    translator.setAttribute("lang", "en");
    translator.textContent =
      "— Ch. " + kural.chapter_number + ": " + kural.chapter_name + " (" + kural.book + ")";

    const seerStrip = document.createElement("div");
    seerStrip.className = "seer-strip";
    seerStrip.hidden = true;
    kural.tamil_line_1.split(/\s+/).filter(Boolean).forEach(function (word, idx) {
      const pill = document.createElement("span");
      pill.className = "seer-pill";
      pill.textContent = (idx + 1) + ". " + word;
      seerStrip.appendChild(pill);
    });
    kural.tamil_line_2.split(/\s+/).filter(Boolean).forEach(function (word, idx) {
      const pill = document.createElement("span");
      pill.className = "seer-pill line-two";
      pill.textContent = (idx + 5) + ". " + word;
      seerStrip.appendChild(pill);
    });

    const controls = document.createElement("div");
    controls.className = "controls";
    const playBtn = document.createElement("button");
    playBtn.type = "button";
    playBtn.className = "play-btn";
    playBtn.title = "Read aloud (Tamil browser TTS)";
    playBtn.setAttribute("aria-label", "Read Kural " + kural.id + " aloud");
    playBtn.textContent = "▶";
    playBtn.addEventListener("click", function () {
      speakTamilKural(kural);
    });
    controls.appendChild(playBtn);

    const seerBtn = document.createElement("button");
    seerBtn.type = "button";
    seerBtn.className = "card-action-btn";
    seerBtn.textContent = "4+3 சீர் · Seers";
    seerBtn.addEventListener("click", function () {
      seerStrip.hidden = !seerStrip.hidden;
    });
    controls.appendChild(seerBtn);

    const isFav = favoriteIds.indexOf(kural.id) >= 0;
    const saveBtn = document.createElement("button");
    saveBtn.type = "button";
    saveBtn.className = "card-action-btn" + (isFav ? " is-saved" : "");
    saveBtn.textContent = isFav ? "★ Saved" : "☆ Save";
    saveBtn.addEventListener("click", function () {
      const savedNow = toggleFavorite(kural.id);
      saveBtn.classList.toggle("is-saved", savedNow);
      saveBtn.textContent = savedNow ? "★ Saved" : "☆ Save";
    });
    controls.appendChild(saveBtn);

    const copyBtn = document.createElement("button");
    copyBtn.type = "button";
    copyBtn.className = "card-action-btn";
    copyBtn.textContent = "Copy";
    copyBtn.addEventListener("click", function () {
      const payload =
        "Kural #" + kural.id + "\n" +
        kural.tamil_line_1 + "\n" +
        kural.tamil_line_2 + "\n\n" +
        kural.english_text;
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(payload).then(function () {
          copyBtn.textContent = "Copied ✓";
          setTimeout(function () { copyBtn.textContent = "Copy"; }, 1400);
        });
      }
    });
    controls.appendChild(copyBtn);

    article.appendChild(topRow);
    article.appendChild(sectionTitle);
    article.appendChild(stage);
    article.appendChild(meaning);
    article.appendChild(translator);
    article.appendChild(controls);
    article.appendChild(seerStrip);
    return article;
  }

  function renderKurals(kurals, summaryText, cardOptions) {
    lastRenderedKurals = Array.isArray(kurals) ? kurals.slice() : [];
    lastRenderedSummary = summaryText || "";
    lastRenderedCardOptions = cardOptions || null;

    clearResults();
    const selectedBook = bookFilter ? bookFilter.value : "";
    const filtered = selectedBook
      ? lastRenderedKurals.filter(function (k) { return k.book === selectedBook; })
      : lastRenderedKurals;

    resultsMeta.textContent = selectedBook
      ? (lastRenderedSummary + " · Filtered by " + selectedBook + " (" + filtered.length + ")")
      : lastRenderedSummary;

    if (!filtered || filtered.length === 0) {
      showStatus("No matching kurals found. Try another Tamil or English word or clear the book filter.");
      return;
    }

    hideStatus();
    const fragment = document.createDocumentFragment();
    for (const k of filtered) {
      fragment.appendChild(createKuralCard(k, cardOptions));
    }
    resultsList.appendChild(fragment);
  }

  async function fetchJson(url, options) {
    const opts = options || {};
    const headers = Object.assign({ Accept: "application/json" }, opts.headers || {});
    const response = await fetch(url, Object.assign({}, opts, { headers: headers }));
    let data = null;
    try {
      data = await response.json();
    } catch (_) {
      data = null;
    }
    if (!response.ok) {
      const detail = data && data.error ? data.error : "Request failed with status " + response.status;
      throw new Error(detail);
    }
    return data;
  }

  async function loadChapters() {
    try {
      const data = await fetchJson("/api/chapters");
      chaptersCache = data;
      populateChapterDropdown(data.chapters);
      renderGroupedChapters(data.books, data.chapters);
    } catch (err) {
      while (chapterSelect.firstChild) {
        chapterSelect.removeChild(chapterSelect.firstChild);
      }
      const opt = document.createElement("option");
      opt.value = "";
      opt.textContent = "Unable to load chapters";
      chapterSelect.appendChild(opt);

      chaptersStatusMessage.textContent = "Network error loading chapters: " + err.message;
      chaptersStatus.classList.add("is-error");
      chaptersStatus.hidden = false;
    }
  }

  function populateChapterDropdown(chapters) {
    while (chapterSelect.firstChild) {
      chapterSelect.removeChild(chapterSelect.firstChild);
    }
    const defaultOpt = document.createElement("option");
    defaultOpt.value = "";
    defaultOpt.textContent = "Select a chapter (1–133)…";
    chapterSelect.appendChild(defaultOpt);

    for (const ch of chapters) {
      const opt = document.createElement("option");
      opt.value = String(ch.chapter_number);
      opt.textContent =
        ch.chapter_number + ". " + ch.chapter_name_ta + " — " + ch.chapter_name + " (" + ch.count + ")";
      chapterSelect.appendChild(opt);
    }
  }

  function renderGroupedChapters(books, chapters) {
    while (chaptersGrouped.firstChild) {
      chaptersGrouped.removeChild(chaptersGrouped.firstChild);
    }
    chaptersStatus.hidden = true;

    for (const book of books) {
      const section = document.createElement("section");
      section.className = "book-group paper-panel";

      const heading = document.createElement("h3");
      heading.className = "book-heading";
      heading.textContent =
        book.name_en +
        " (" +
        book.name_ta +
        ") — " +
        book.chapters_count +
        " chapters, " +
        book.kurals_count +
        " kurals";
      section.appendChild(heading);

      const grid = document.createElement("div");
      grid.className = "chapter-grid";

      const bookChapters = chapters.filter(function (c) {
        return c.book_no === book.book_no;
      });

      for (const ch of bookChapters) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "chapter-tile";
        btn.addEventListener("click", function () {
          setActiveView("home");
          chapterSelect.value = String(ch.chapter_number);
          searchInput.value = "";
          clearSearchBtn.hidden = true;
          loadChapterKurals(ch.chapter_number);
        });

        const num = document.createElement("span");
        num.className = "chapter-tile-num";
        num.textContent = "Chapter " + ch.chapter_number + " · " + ch.count + " kurals";

        const ta = document.createElement("span");
        ta.className = "chapter-tile-ta";
        ta.setAttribute("lang", "ta");
        ta.textContent = ch.chapter_name_ta;

        const en = document.createElement("span");
        en.className = "chapter-tile-en";
        en.setAttribute("lang", "en");
        en.textContent = ch.chapter_name;

        btn.appendChild(num);
        btn.appendChild(ta);
        btn.appendChild(en);
        grid.appendChild(btn);
      }

      section.appendChild(grid);
      chaptersGrouped.appendChild(section);
    }
  }

  async function runSearch(query) {
    const trimmed = query.trim();
    if (!trimmed) {
      if (chapterSelect.value) {
        await loadChapterKurals(Number(chapterSelect.value));
      } else {
        showEmptyHome();
      }
      return;
    }

    lastAction = function () {
      return runSearch(query);
    };

    clearResults();
    resultsMeta.textContent = "";
    showStatus("Searching kurals…", { loading: true });

    try {
      const data = await fetchJson("/api/search?q=" + encodeURIComponent(trimmed) + "&limit=100");
      renderKurals(
        data.results,
        'Found ' + data.count + ' kural(s) matching "' + data.query + '"'
      );
    } catch (err) {
      resultsMeta.textContent = "";
      showStatus("Unable to complete search: " + err.message, {
        isError: true,
        allowRetry: true,
      });
    }
  }

  async function loadChapterKurals(chapterNumber) {
    lastAction = function () {
      return loadChapterKurals(chapterNumber);
    };

    clearResults();
    resultsMeta.textContent = "";
    showStatus("Loading chapter " + chapterNumber + "…", { loading: true });

    try {
      const data = await fetchJson("/api/kurals?chapter=" + encodeURIComponent(String(chapterNumber)));
      const first = data.kurals[0];
      const title = first
        ? "Chapter " + first.chapter_number + ": " + first.chapter_name + " (" + first.chapter_name_ta + ") — " + data.count + " kurals"
        : "Chapter " + chapterNumber;
      renderKurals(data.kurals, title);
    } catch (err) {
      showStatus("Unable to load chapter: " + err.message, {
        isError: true,
        allowRetry: true,
      });
    }
  }

  async function loadKuralById(kuralId) {
    lastAction = function () {
      return loadKuralById(kuralId);
    };

    clearResults();
    resultsMeta.textContent = "";
    showStatus("Loading Kural #" + kuralId + "…", { loading: true });

    try {
      const kural = await fetchJson("/api/kurals/" + encodeURIComponent(String(kuralId)));
      renderKurals([kural], "Palm-leaf reader · Use ← and → to step through all 1,330 kurals", {
        showStepNav: true,
      });
    } catch (err) {
      showStatus("Unable to load kural: " + err.message, {
        isError: true,
        allowRetry: true,
      });
    }
  }

  async function loadRandomKural() {
    lastAction = loadRandomKural;
    clearResults();
    resultsMeta.textContent = "";
    showStatus("Fetching a random kural…", { loading: true });

    try {
      const kural = await fetchJson("/api/kurals/random");
      renderKurals([kural], "Random kural · Use ← and → to step through kurals", {
        showStepNav: true,
      });
    } catch (err) {
      showStatus("Unable to fetch a random kural: " + err.message, {
        isError: true,
        allowRetry: true,
      });
    }
  }

  function showEmptyHome() {
    clearResults();
    resultsMeta.textContent = "";
    showStatus("Type a Tamil or English word, pick a chapter, or click Random Kural to begin.");
  }

  /* Safe DOM formatter: turns **bold**, *italic*, headings, and lists into real nodes without innerHTML */
  function appendInlineFormatted(parent, text) {
    const tokenRegex = /(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`)/g;
    let lastIndex = 0;
    let match;
    while ((match = tokenRegex.exec(text)) !== null) {
      if (match.index > lastIndex) {
        parent.appendChild(document.createTextNode(text.slice(lastIndex, match.index)));
      }
      const token = match[0];
      if (token.startsWith("**") && token.endsWith("**")) {
        const strong = document.createElement("strong");
        strong.textContent = token.slice(2, -2);
        parent.appendChild(strong);
      } else if (token.startsWith("*") && token.endsWith("*")) {
        const em = document.createElement("em");
        em.textContent = token.slice(1, -1);
        parent.appendChild(em);
      } else if (token.startsWith("`") && token.endsWith("`")) {
        const code = document.createElement("code");
        code.textContent = token.slice(1, -1);
        parent.appendChild(code);
      }
      lastIndex = tokenRegex.lastIndex;
    }
    if (lastIndex < text.length) {
      parent.appendChild(document.createTextNode(text.slice(lastIndex)));
    }
  }

  function renderFormattedReply(container, rawText) {
    const lines = String(rawText || "").replace(/\r\n/g, "\n").split("\n");
    let currentList = null;
    let currentListType = null;

    function flushList() {
      if (currentList) {
        container.appendChild(currentList);
        currentList = null;
        currentListType = null;
      }
    }

    for (const rawLine of lines) {
      const line = rawLine.trim();
      if (!line) {
        flushList();
        continue;
      }

      const headingMatch = line.match(/^#{1,4}\s+(.+)$/);
      if (headingMatch) {
        flushList();
        const h4 = document.createElement("h4");
        appendInlineFormatted(h4, headingMatch[1]);
        container.appendChild(h4);
        continue;
      }

      const ulMatch = line.match(/^[-*•]\s+(.+)$/);
      if (ulMatch) {
        if (currentListType !== "ul") {
          flushList();
          currentList = document.createElement("ul");
          currentListType = "ul";
        }
        const li = document.createElement("li");
        appendInlineFormatted(li, ulMatch[1]);
        currentList.appendChild(li);
        continue;
      }

      const olMatch = line.match(/^\d+[.)]\s+(.+)$/);
      if (olMatch) {
        if (currentListType !== "ol") {
          flushList();
          currentList = document.createElement("ol");
          currentListType = "ol";
        }
        const li = document.createElement("li");
        appendInlineFormatted(li, olMatch[1]);
        currentList.appendChild(li);
        continue;
      }

      flushList();
      const p = document.createElement("p");
      appendInlineFormatted(p, line);
      container.appendChild(p);
    }
    flushList();
  }

  /* ChatGPT-style Chatbot Helpers */
  function appendChatMessage(role, text, kurals, isError) {
    const bubble = document.createElement("div");
    bubble.className =
      "chat-msg " +
      (role === "user" ? "chat-msg-user" : "chat-msg-assistant") +
      (isError ? " chat-msg-error" : "");

    const roleLabel = document.createElement("span");
    roleLabel.className = "chat-role-label";
    roleLabel.textContent = role === "user" ? "You" : "Thirukkural AI";
    bubble.appendChild(roleLabel);

    if (role === "assistant" && Array.isArray(kurals) && kurals.length > 0) {
      const kuralSectionLabel = document.createElement("span");
      kuralSectionLabel.className = "chat-section-label";
      kuralSectionLabel.textContent = "Referenced Kurals · திருக்குறள்";
      bubble.appendChild(kuralSectionLabel);

      const kuralsWrap = document.createElement("div");
      kuralsWrap.className = "chat-kurals-wrap";
      for (const k of kurals) {
        kuralsWrap.appendChild(createKuralCard(k));
      }
      bubble.appendChild(kuralsWrap);

      const guideSectionLabel = document.createElement("span");
      guideSectionLabel.className = "chat-section-label";
      guideSectionLabel.textContent = "Meaning & Guidance";
      bubble.appendChild(guideSectionLabel);
    }

    const textWrap = document.createElement("div");
    textWrap.className = "chat-reply-text";
    if (role === "user") {
      const p = document.createElement("p");
      p.textContent = String(text || "");
      textWrap.appendChild(p);
    } else {
      renderFormattedReply(textWrap, text);
    }
    bubble.appendChild(textWrap);

    chatMessages.appendChild(bubble);
    chatMessages.scrollTop = chatMessages.scrollHeight;
    return bubble;
  }

  function initChatWelcome() {
    while (chatMessages.firstChild) {
      chatMessages.removeChild(chatMessages.firstChild);
    }
    chatHistory = [];
    appendChatMessage(
      "assistant",
      "Vanakkam! Say hi or ask any question about life, leadership, friendship, virtue, or a specific Kural number (1–1330). When a topic matches Thirukkural teachings, I will present the palm-leaf Kural cards and explain how they apply.",
      []
    );
  }

  async function sendChatMessage(rawMessage) {
    const message = rawMessage.trim();
    if (!message) {
      return;
    }

    appendChatMessage("user", message, []);
    chatInput.value = "";
    chatInput.disabled = true;
    chatSendBtn.disabled = true;

    const pendingBubble = appendChatMessage(
      "assistant",
      "Thinking…",
      []
    );

    try {
      const data = await fetchJson("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          message: message,
          history: chatHistory,
        }),
      });

      chatMessages.removeChild(pendingBubble);
      appendChatMessage("assistant", data.reply, data.kurals || []);

      chatHistory.push({ role: "user", content: message });
      chatHistory.push({ role: "assistant", content: data.reply });
      if (chatHistory.length > 12) {
        chatHistory = chatHistory.slice(-12);
      }
    } catch (err) {
      chatMessages.removeChild(pendingBubble);
      appendChatMessage("assistant", "Error: " + err.message, [], true);
    } finally {
      chatInput.disabled = false;
      chatSendBtn.disabled = false;
      chatInput.focus();
    }
  }

  navOverview.addEventListener("click", function () {
    setActiveView("overview");
  });

  navHome.addEventListener("click", function () {
    setActiveView("home");
  });

  heroGoVoice.addEventListener("click", function () {
    setActiveView("wellbeing");
  });

  heroGoReader.addEventListener("click", function () {
    setActiveView("home");
  });

  heroGoFacts.addEventListener("click", function () {
    setActiveView("facts");
    if (!factsCache) {
      loadFactsDashboard();
    }
  });

  overviewShuffleBtn.addEventListener("click", function () {
    overviewStyle = window.KuralArtifacts.pickRandomArtifactStyle(overviewStyle);
    renderOverviewFeatured();
  });

  function renderOverviewFeatured() {
    if (!overviewKural || !overviewFeaturedKural) {
      return;
    }
    while (overviewFeaturedKural.firstChild) {
      overviewFeaturedKural.removeChild(overviewFeaturedKural.firstChild);
    }
    overviewFeaturedKural.appendChild(createKuralCard(overviewKural, { artifactStyle: overviewStyle }));
  }

  async function loadOverviewFeatured() {
    const now = new Date();
    const start = new Date(now.getFullYear(), 0, 0);
    const dayOfYear = Math.floor((now - start) / 86400000);
    const dailyId = ((dayOfYear * 37) % 1330) + 1;
    try {
      overviewKural = await fetchJson("/api/kurals/" + encodeURIComponent(String(dailyId)));
      renderOverviewFeatured();
    } catch (_) {
      // Fallback handled if offline
    }
  }

  navWellbeing.addEventListener("click", function () {
    setActiveView("wellbeing");
  });

  navFacts.addEventListener("click", function () {
    setActiveView("facts");
    if (!factsCache) {
      loadFactsDashboard();
    }
  });

  navChapters.addEventListener("click", function () {
    setActiveView("chapters");
    if (!chaptersCache) {
      loadChapters();
    }
  });

  navChat.addEventListener("click", function () {
    setActiveView("chat");
  });

  bookFilter.addEventListener("change", function () {
    if (lastRenderedKurals.length > 0) {
      renderKurals(lastRenderedKurals, lastRenderedSummary, lastRenderedCardOptions);
    }
  });

  artifactSelect.addEventListener("change", function () {
    currentArtifactStyle = artifactSelect.value || "plank";
    if (lastRenderedKurals.length > 0) {
      renderKurals(lastRenderedKurals, lastRenderedSummary, lastRenderedCardOptions);
    }
  });

  shuffleArtifactBtn.addEventListener("click", function () {
    const nextStyle = window.KuralArtifacts.pickRandomArtifactStyle(currentArtifactStyle);
    currentArtifactStyle = nextStyle;
    artifactSelect.value = nextStyle;
    if (lastRenderedKurals.length > 0) {
      renderKurals(lastRenderedKurals, lastRenderedSummary, lastRenderedCardOptions);
    }
  });

  function jumpToEnteredKural() {
    const num = Number(jumpIdInput.value);
    if (Number.isInteger(num) && num >= 1 && num <= 1330) {
      searchInput.value = "";
      clearSearchBtn.hidden = true;
      chapterSelect.value = "";
      loadKuralById(num);
    } else {
      showStatus("Enter a valid Kural number between 1 and 1330.", { isError: true });
    }
  }

  jumpIdBtn.addEventListener("click", jumpToEnteredKural);
  jumpIdInput.addEventListener("keydown", function (event) {
    if (event.key === "Enter") {
      event.preventDefault();
      jumpToEnteredKural();
    }
  });

  dailyBtn.addEventListener("click", function () {
    const now = new Date();
    const start = new Date(now.getFullYear(), 0, 0);
    const dayOfYear = Math.floor((now - start) / 86400000);
    const dailyId = ((dayOfYear * 37) % 1330) + 1;
    searchInput.value = "";
    clearSearchBtn.hidden = true;
    chapterSelect.value = "";
    loadKuralById(dailyId);
  });

  favoritesBtn.addEventListener("click", async function () {
    if (favoriteIds.length === 0) {
      clearResults();
      resultsMeta.textContent = "Saved Favorites (0)";
      showStatus("No saved Kurals yet. Click ☆ Save on any Kural card to bookmark it here.");
      return;
    }
    clearResults();
    resultsMeta.textContent = "Loading " + favoriteIds.length + " saved Kural(s)…";
    showStatus("Loading saved Kurals…", { loading: true });
    try {
      const items = await Promise.all(
        favoriteIds.map(function (id) {
          return fetchJson("/api/kurals/" + encodeURIComponent(String(id)));
        })
      );
      renderKurals(items, "★ Saved Kurals (" + items.length + ")");
    } catch (err) {
      showStatus("Unable to load saved Kurals: " + err.message, { isError: true });
    }
  });

  /* ---------- Live Conversational Voice Agent (Tamil/English + LLM) ---------- */
  let liveSessionActive = false;
  let speechRec = null;

  function setOrbState(stateName) {
    if (voiceOrbContainer) {
      voiceOrbContainer.setAttribute("data-state", stateName);
    }
  }

  function stopSpeaking() {
    try {
      if ("speechSynthesis" in window) {
        window.speechSynthesis.cancel();
      }
    } catch (_) {
      // ignore
    }
    if (!liveSessionActive) {
      setOrbState("idle");
    }
  }

  function speakAgentReply(text, langCode, onDone) {
    if (!("speechSynthesis" in window) || !text) {
      setOrbState("idle");
      if (typeof onDone === "function") {
        onDone();
      }
      return;
    }
    try {
      window.speechSynthesis.cancel();
      const u = new SpeechSynthesisUtterance(text);
      u.lang = langCode || (wbLangSelect.value === "en" ? "en-IN" : "ta-IN");
      u.rate = 0.94;
      setOrbState("speaking");
      wbVoiceStatus.textContent = "🔊 Speaking response (" + u.lang + ")…";
      u.onend = function () {
        setOrbState("idle");
        if (typeof onDone === "function") {
          onDone();
        }
      };
      u.onerror = function () {
        setOrbState("idle");
        if (typeof onDone === "function") {
          onDone();
        }
      };
      window.speechSynthesis.speak(u);
    } catch (_) {
      setOrbState("idle");
      if (typeof onDone === "function") {
        onDone();
      }
    }
  }

  function appendVoiceTurn(role, text, kurals, metaLabel, isError) {
    const bubble = document.createElement("div");
    bubble.className =
      "chat-msg " +
      (role === "user" ? "chat-msg-user" : "chat-msg-assistant") +
      (isError ? " chat-msg-error" : "");

    const roleLabel = document.createElement("span");
    roleLabel.className = "chat-role-label";
    roleLabel.textContent = role === "user"
      ? "You (🎙 Voice / Text)"
      : ("Thiruvalluvar Voice Agent" + (metaLabel ? " · " + metaLabel : ""));
    bubble.appendChild(roleLabel);

    if (role === "assistant" && Array.isArray(kurals) && kurals.length > 0) {
      const kuralsWrap = document.createElement("div");
      kuralsWrap.className = "chat-kurals-wrap";
      kurals.forEach(function (k, idx) {
        const wbStyle = idx === 0 ? "kolam" : window.KuralArtifacts.pickRandomArtifactStyle();
        kuralsWrap.appendChild(createKuralCard(k, { artifactStyle: wbStyle }));
      });
      bubble.appendChild(kuralsWrap);
    }

    const textWrap = document.createElement("div");
    textWrap.className = "chat-reply-text";
    if (role === "user") {
      const p = document.createElement("p");
      p.textContent = String(text || "");
      textWrap.appendChild(p);
    } else {
      renderFormattedReply(textWrap, text);
    }
    bubble.appendChild(textWrap);

    if (role === "assistant" && !isError && text) {
      const replayBtn = document.createElement("button");
      replayBtn.type = "button";
      replayBtn.className = "card-action-btn";
      replayBtn.textContent = "🔊 Replay Voice";
      replayBtn.addEventListener("click", function () {
        speakAgentReply(text, wbLangSelect.value === "en" ? "en-IN" : "ta-IN");
      });
      bubble.appendChild(replayBtn);
    }

    voiceThread.appendChild(bubble);
    voiceThread.scrollTop = voiceThread.scrollHeight;
    return bubble;
  }

  function initVoiceWelcome() {
    while (voiceThread.firstChild) {
      voiceThread.removeChild(voiceThread.firstChild);
    }
    voiceHistory = [];
    appendVoiceTurn(
      "assistant",
      "வணக்கம்! Vanakkam! I am your live Thirukkural Well-being Voice Agent. Press **Start Live Voice Conversation** (or speak/type below) and I will listen, reflect with our LLM + verified Kurals, and speak back to you.",
      [],
      "Ready"
    );
  }

  function renderJournal() {
    while (wbJournalList.firstChild) {
      wbJournalList.removeChild(wbJournalList.firstChild);
    }
    if (journalEntries.length === 0) {
      const empty = document.createElement("li");
      empty.className = "journal-item";
      empty.textContent = "No entries yet. Ask for guidance and save a reflection.";
      wbJournalList.appendChild(empty);
      return;
    }
    journalEntries.slice().reverse().forEach(function (entry) {
      const li = document.createElement("li");
      li.className = "journal-item";
      const meta = document.createElement("div");
      meta.className = "journal-item-meta";
      meta.textContent = entry.date + " · " + entry.title;
      const body = document.createElement("div");
      body.textContent = entry.note;
      li.appendChild(meta);
      li.appendChild(body);
      wbJournalList.appendChild(li);
    });
  }

  async function runVoiceAgentTurn(rawText, themeHint) {
    const message = (rawText || "").trim();
    if (!message) {
      return;
    }
    wbSubmitBtn.disabled = true;
    appendVoiceTurn("user", message, []);
    wellbeingInput.value = "";
    setOrbState("thinking");
    wbVoiceStatus.textContent = "✨ Thinking with Thirukkural LLM & corpus…";
    const pending = appendVoiceTurn("assistant", "Thinking…", [], "LLM");

    try {
      const lang = wbLangSelect.value || "ta";
      const data = await fetchJson("/api/voice/agent", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          message: message,
          history: voiceHistory,
          language: lang,
          mode: themeHint || "wellbeing",
        }),
      });
      voiceThread.removeChild(pending);
      lastWellbeingResult = {
        title_ta: data.theme || "நலவாழ்வு",
        title_en: "Voice Guidance",
        practice_en: data.spoken_reply || data.reply,
        kurals: data.kurals || [],
      };
      appendVoiceTurn("assistant", data.reply, data.kurals || [], data.model || "local-open-corpus");

      voiceHistory.push({ role: "user", content: message });
      voiceHistory.push({ role: "assistant", content: data.reply });
      if (voiceHistory.length > 10) {
        voiceHistory = voiceHistory.slice(-10);
      }

      const spokenText = data.spoken_reply || data.reply;
      speakAgentReply(spokenText, data.spoken_lang, function () {
        if (liveSessionActive && wbAutoLoop.checked) {
          startBrowserSpeechTurn();
        } else {
          wbVoiceStatus.textContent = "Turn complete. Speak or type to continue.";
        }
      });
    } catch (err) {
      voiceThread.removeChild(pending);
      setOrbState("idle");
      appendVoiceTurn("assistant", "Error: " + err.message, [], "Error", true);
      wbVoiceStatus.textContent = "Voice turn error: " + err.message;
    } finally {
      wbSubmitBtn.disabled = false;
    }
  }

  function startBrowserSpeechTurn() {
    const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRec) {
      liveSessionActive = false;
      wbLiveSessionBtn.classList.remove("is-recording");
      wbLiveSessionBtn.textContent = "🎙 Start Live Voice Conversation";
      wbVoiceStatus.textContent = "Live browser SpeechRecognition is unavailable here. Use '⏺ Record 16kHz WAV (IndicConformer)' or type below.";
      return;
    }
    if (speechRec) {
      return;
    }
    stopSpeaking();
    const rec = new SpeechRec();
    speechRec = rec;
    const langTag = wbLangSelect.value === "en" ? "en-IN" : "ta-IN";
    rec.lang = langTag;
    rec.interimResults = true;
    rec.maxAlternatives = 1;
    setOrbState("listening");
    wbVoiceStatus.textContent = "🎙 Listening (" + langTag + ")… Speak naturally.";

    let finalTranscript = "";
    rec.onresult = function (event) {
      const res = event.results[event.results.length - 1];
      const text = res && res[0] ? res[0].transcript : "";
      wellbeingInput.value = text;
      if (res && res.isFinal) {
        finalTranscript = text.trim();
      }
    };
    rec.onerror = function (event) {
      setOrbState("idle");
      wbVoiceStatus.textContent = "Mic status: " + event.error + " (Click Start Live Voice Conversation to retry)";
      if (event.error === "not-allowed" || event.error === "service-not-allowed") {
        liveSessionActive = false;
        wbLiveSessionBtn.classList.remove("is-recording");
        wbLiveSessionBtn.textContent = "🎙 Start Live Voice Conversation";
      }
    };
    rec.onend = function () {
      speechRec = null;
      if (finalTranscript) {
        runVoiceAgentTurn(finalTranscript, null);
      } else if (!liveSessionActive) {
        setOrbState("idle");
      } else {
        setOrbState("idle");
        wbVoiceStatus.textContent = "No speech detected. Click Start Live Voice Conversation or speak again.";
      }
    };
    rec.start();
  }

  function stopLiveSession() {
    liveSessionActive = false;
    if (speechRec) {
      try { speechRec.stop(); } catch (_) {}
      speechRec = null;
    }
    stopSpeaking();
    setOrbState("idle");
    wbLiveSessionBtn.classList.remove("is-recording");
    wbLiveSessionBtn.textContent = "🎙 Start Live Voice Conversation";
    wbVoiceStatus.textContent = "Live voice session paused.";
  }

  wbLiveSessionBtn.addEventListener("click", function () {
    if (liveSessionActive) {
      stopLiveSession();
      return;
    }
    liveSessionActive = true;
    wbLiveSessionBtn.classList.add("is-recording");
    wbLiveSessionBtn.textContent = "⏹ Stop Live Voice Session";
    const langTag = wbLangSelect.value === "en" ? "en-IN" : "ta-IN";
    const greeting = langTag === "en-IN"
      ? "Vanakkam! I am listening. How are you feeling today?"
      : "வணக்கம்! சொல்லுங்கள், நான் கேட்கிறேன்.";
    speakAgentReply(greeting, langTag, function () {
      if (liveSessionActive) {
        startBrowserSpeechTurn();
      }
    });
  });

  wbStopSpeakBtn.addEventListener("click", function () {
    stopLiveSession();
  });

  wbClearVoiceBtn.addEventListener("click", function () {
    stopLiveSession();
    initVoiceWelcome();
  });

  wellbeingForm.addEventListener("submit", function (event) {
    event.preventDefault();
    const q = wellbeingInput.value.trim();
    if (!q) {
      return;
    }
    runVoiceAgentTurn(q, null);
  });

  wellbeingChips.forEach(function (chip) {
    chip.addEventListener("click", function () {
      const theme = chip.getAttribute("data-theme");
      const query = chip.getAttribute("data-query") || "";
      runVoiceAgentTurn(query, theme);
    });
  });

  wbSaveJournalBtn.addEventListener("click", function () {
    if (!lastWellbeingResult) {
      return;
    }
    const ids = (lastWellbeingResult.kurals || []).map(function (k) { return "#" + k.id; }).join(", ");
    journalEntries.push({
      date: new Date().toLocaleDateString(),
      title: lastWellbeingResult.title_ta,
      note: (ids ? "(" + ids + ") — " : "") + lastWellbeingResult.practice_en,
    });
    if (journalEntries.length > 30) {
      journalEntries = journalEntries.slice(-30);
    }
    saveStoredArray(JOURNAL_STORAGE_KEY, journalEntries);
    renderJournal();
    wbSaveJournalBtn.textContent = "Saved ✓";
    setTimeout(function () { wbSaveJournalBtn.textContent = "✍ Save Last"; }, 1400);
  });

  wbExportJournalBtn.addEventListener("click", function () {
    const content = journalEntries.map(function (e) {
      return "- [" + e.date + "] **" + e.title + "**: " + e.note;
    }).join("\n");
    const blob = new Blob([content || "No journal entries yet."], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "thirukkural-wellbeing-journal.md";
    a.click();
    URL.revokeObjectURL(url);
  });

  /* Pure Web Audio 16 kHz Mono PCM WAV Recorder for AI4Bharat IndicConformer */
  let wavRecState = null;

  function downsampleTo16k(floatBuf, inputRate) {
    if (inputRate === 16000) {
      return floatBuf;
    }
    const ratio = inputRate / 16000;
    const newLen = Math.max(1, Math.round(floatBuf.length / ratio));
    const out = new Float32Array(newLen);
    for (let i = 0; i < newLen; i++) {
      const idx = Math.min(floatBuf.length - 1, Math.floor(i * ratio));
      out[i] = floatBuf[idx];
    }
    return out;
  }

  function encodeWav16kMono(samples) {
    const buffer = new ArrayBuffer(44 + samples.length * 2);
    const view = new DataView(buffer);
    function writeStr(offset, str) {
      for (let i = 0; i < str.length; i++) {
        view.setUint8(offset + i, str.charCodeAt(i));
      }
    }
    writeStr(0, "RIFF");
    view.setUint32(4, 36 + samples.length * 2, true);
    writeStr(8, "WAVE");
    writeStr(12, "fmt ");
    view.setUint32(16, 16, true);
    view.setUint16(20, 1, true);
    view.setUint16(22, 1, true);
    view.setUint32(24, 16000, true);
    view.setUint32(28, 32000, true);
    view.setUint16(32, 2, true);
    view.setUint16(34, 16, true);
    writeStr(36, "data");
    view.setUint32(40, samples.length * 2, true);
    let pos = 44;
    for (let i = 0; i < samples.length; i++) {
      const s = Math.max(-1, Math.min(1, samples[i]));
      view.setInt16(pos, s < 0 ? s * 0x8000 : s * 0x7fff, true);
      pos += 2;
    }
    return new Blob([buffer], { type: "audio/wav" });
  }

  async function sendWavToIndicConformer(wavBlob) {
    wbVoiceStatus.textContent = "Transcribing Tamil speech via AI4Bharat IndicConformer…";
    try {
      const resp = await fetch("/api/voice/transcribe", {
        method: "POST",
        headers: { "Content-Type": "audio/wav" },
        body: wavBlob,
      });
      const data = await resp.json();
      if (!resp.ok) {
        throw new Error(data && data.error ? data.error : "Transcription service unavailable");
      }
      const text = (data.text || "").trim();
      wellbeingInput.value = text;
      wbVoiceStatus.textContent = "IndicConformer (" + data.engine + "): " + (text || "[empty]");
      if (text) {
        runVoiceAgentTurn(text, null);
      }
    } catch (err) {
      setOrbState("idle");
      wbVoiceStatus.textContent = "IndicConformer info: " + err.message + " (Tip: Use '🎙 Start Live Voice Conversation' for instant browser ASR!)";
    }
  }

  wbWavRecBtn.addEventListener("click", async function () {
    if (wavRecState) {
      const st = wavRecState;
      wavRecState = null;
      st.processor.disconnect();
      st.source.disconnect();
      st.stream.getTracks().forEach(function (t) { t.stop(); });
      const total = st.chunks.reduce(function (acc, c) { return acc + c.length; }, 0);
      const merged = new Float32Array(total);
      let off = 0;
      st.chunks.forEach(function (c) { merged.set(c, off); off += c.length; });
      const resampled = downsampleTo16k(merged, st.sampleRate);
      const wavBlob = encodeWav16kMono(resampled);
      st.ctx.close();
      wbWavRecBtn.classList.remove("is-recording");
      wbWavRecBtn.textContent = "⏺ Record 16kHz WAV → IndicConformer";
      sendWavToIndicConformer(wavBlob);
      return;
    }

    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      wbVoiceStatus.textContent = "Microphone capture is unavailable in this browser context.";
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      const ctx = new AudioCtx();
      const source = ctx.createMediaStreamSource(stream);
      const processor = ctx.createScriptProcessor(4096, 1, 1);
      const chunks = [];
      processor.onaudioprocess = function (ev) {
        chunks.push(new Float32Array(ev.inputBuffer.getChannelData(0)));
      };
      source.connect(processor);
      processor.connect(ctx.destination);
      wavRecState = { stream: stream, ctx: ctx, source: source, processor: processor, chunks: chunks, sampleRate: ctx.sampleRate };
      wbWavRecBtn.classList.add("is-recording");
      wbWavRecBtn.textContent = "⏹ Stop & Transcribe WAV";
      wbVoiceStatus.textContent = "Recording 16 kHz mono WAV… Click again to send to IndicConformer.";
    } catch (err) {
      wbVoiceStatus.textContent = "Mic permission error: " + err.message;
    }
  });

  wbWavFile.addEventListener("change", function () {
    const file = wbWavFile.files && wbWavFile.files[0];
    if (file) {
      sendWavToIndicConformer(file);
    }
    wbWavFile.value = "";
  });

  /* 4-4-4 Calm Breathing Pacer */
  let breathTimer = null;
  let breathTick = 0;
  const BREATH_PHASES = [
    { label: "மூச்சை உள்ளிழு · Inhale", radius: 70 },
    { label: "மூச்சை நிறுத்து · Hold", radius: 70 },
    { label: "மெதுவாக வெளியிடு · Exhale", radius: 34 },
  ];

  breathToggleBtn.addEventListener("click", function () {
    if (breathTimer) {
      clearInterval(breathTimer);
      breathTimer = null;
      breathToggleBtn.textContent = "Start Breathing (4-4-4)";
      breathPhase.textContent = "தொடங்க அழுத்தவும் · Press Start";
      breathCount.textContent = "4s";
      breathRing.setAttribute("r", "44");
      return;
    }
    breathTick = 0;
    breathToggleBtn.textContent = "Stop Breathing";
    function stepBreath() {
      const phaseIdx = Math.floor(breathTick / 4) % BREATH_PHASES.length;
      const secLeft = 4 - (breathTick % 4);
      const phase = BREATH_PHASES[phaseIdx];
      breathPhase.textContent = phase.label;
      breathCount.textContent = secLeft + "s";
      breathRing.setAttribute("r", String(phase.radius));
      breathTick += 1;
    }
    stepBreath();
    breathTimer = setInterval(stepBreath, 1000);
  });

  /* ---------- Facts & Figures Dashboard ---------- */
  function createKpiCard(value, label, sub) {
    const card = document.createElement("div");
    card.className = "paper-panel kpi-card";
    const v = document.createElement("div");
    v.className = "kpi-value";
    v.textContent = value;
    const l = document.createElement("div");
    l.className = "kpi-label";
    l.textContent = label;
    const s = document.createElement("div");
    s.className = "kpi-sub";
    s.textContent = sub;
    card.appendChild(v);
    card.appendChild(l);
    card.appendChild(s);
    return card;
  }

  function createBarRow(label, count, maxCount) {
    const row = document.createElement("div");
    row.className = "bar-row";
    const lbl = document.createElement("span");
    lbl.textContent = label;
    const track = document.createElement("div");
    track.className = "bar-track";
    const fill = document.createElement("div");
    fill.className = "bar-fill";
    fill.style.width = Math.max(4, Math.round((count / maxCount) * 100)) + "%";
    track.appendChild(fill);
    const num = document.createElement("span");
    num.textContent = String(count);
    row.appendChild(lbl);
    row.appendChild(track);
    row.appendChild(num);
    return row;
  }

  async function loadFactsDashboard() {
    while (factsDashboard.firstChild) {
      factsDashboard.removeChild(factsDashboard.firstChild);
    }
    const loading = document.createElement("div");
    loading.className = "paper-panel status-banner";
    loading.textContent = "Computing live Thirukkural facts & figures…";
    factsDashboard.appendChild(loading);

    try {
      const data = await fetchJson("/api/facts");
      factsCache = data;
      while (factsDashboard.firstChild) {
        factsDashboard.removeChild(factsDashboard.firstChild);
      }

      const c = data.corpus;
      const pctMeter = ((c.exact_4_plus_3_seer_kurals / c.total_kurals) * 100).toFixed(1) + "%";

      const kpiGrid = document.createElement("div");
      kpiGrid.className = "stats-kpi-grid";
      kpiGrid.appendChild(createKpiCard(String(c.total_kurals), "Total Kurals · மொத்த குறள்கள்", c.total_chapters + " chapters · 10 per chapter"));
      kpiGrid.appendChild(createKpiCard(c.exact_4_plus_3_seer_kurals + " (" + pctMeter + ")", "Exact 4+3 Seer Meter", "4 words line 1 + 3 words line 2"));
      kpiGrid.appendChild(createKpiCard(String(c.unique_tamil_words), "Unique Tamil Words", c.total_tamil_tokens + " total Tamil word tokens"));
      kpiGrid.appendChild(createKpiCard("120M / 600M", "AI4Bharat IndicConformer", "MIT Open-Source Tamil ASR (16kHz)"));
      factsDashboard.appendChild(kpiGrid);

      const twoCol = document.createElement("div");
      twoCol.className = "facts-two-col";

      const booksPanel = document.createElement("div");
      booksPanel.className = "paper-panel facts-panel";
      const booksHead = document.createElement("h3");
      booksHead.className = "book-heading";
      booksHead.textContent = "Distribution by Book (முப்பால்) & Iyal (இயல்கள்)";
      booksPanel.appendChild(booksHead);
      (data.books || []).forEach(function (b) {
        booksPanel.appendChild(createBarRow(b.name_ta + " (" + b.name_en + ")", b.kurals_count, 700));
      });
      const iyalSub = document.createElement("h4");
      iyalSub.textContent = "10 Iyals (Divisions)";
      booksPanel.appendChild(iyalSub);
      (data.iyals || []).forEach(function (iy) {
        booksPanel.appendChild(createBarRow(iy.name_ta, iy.kurals_count, 250));
      });

      const voicePanel = document.createElement("div");
      voicePanel.className = "paper-panel facts-panel";
      const voiceHead = document.createElement("h3");
      voiceHead.className = "book-heading";
      voiceHead.textContent = "Free & Open-Source Tamil Voice Stack";
      voicePanel.appendChild(voiceHead);
      const vs = data.voice_stack;
      const specList = document.createElement("ul");
      specList.className = "spec-list";
      [
        ["ASR Engine", vs.asr_name + " (" + vs.license + ")"],
        ["Tamil Monolingual Model", vs.monolingual_ta_model + " — " + vs.monolingual_ta_params],
        ["Multilingual 22-Lang Model", vs.multilingual_model + " — " + vs.multilingual_params],
        ["Required Audio Format", vs.audio_format],
        ["Tamil TTS Output", vs.tts_model],
      ].forEach(function (pair) {
        const li = document.createElement("li");
        const strong = document.createElement("strong");
        strong.textContent = pair[0] + ": ";
        li.appendChild(strong);
        li.appendChild(document.createTextNode(pair[1]));
        specList.appendChild(li);
      });
      voicePanel.appendChild(specList);

      const charsHead = document.createElement("h4");
      charsHead.textContent = "Most Frequent Starting Tamil Letters";
      voicePanel.appendChild(charsHead);
      const charGrid = document.createElement("div");
      charGrid.className = "token-chip-grid";
      (c.top_starting_chars || []).forEach(function (item) {
        const chip = document.createElement("span");
        chip.className = "token-chip";
        chip.textContent = item.char + " · " + item.count;
        charGrid.appendChild(chip);
      });
      voicePanel.appendChild(charGrid);

      const wordsHead = document.createElement("h4");
      wordsHead.textContent = "Most Frequent Tamil Words in Corpus";
      voicePanel.appendChild(wordsHead);
      const wordGrid = document.createElement("div");
      wordGrid.className = "token-chip-grid";
      (c.top_tamil_words || []).forEach(function (item) {
        const chip = document.createElement("span");
        chip.className = "token-chip";
        chip.textContent = item.word + " (" + item.count + ")";
        wordGrid.appendChild(chip);
      });
      voicePanel.appendChild(wordGrid);

      twoCol.appendChild(booksPanel);
      twoCol.appendChild(voicePanel);
      factsDashboard.appendChild(twoCol);

      if (c.shortest_kural && c.longest_kural) {
        const extremesPanel = document.createElement("div");
        extremesPanel.className = "paper-panel facts-panel";
        const exHead = document.createElement("h3");
        exHead.className = "book-heading";
        exHead.textContent = "Corpus Extremes: Shortest (#" + c.shortest_kural.id + ", " + c.shortest_kural.chars + " chars) & Longest (#" + c.longest_kural.id + ", " + c.longest_kural.chars + " chars)";
        extremesPanel.appendChild(exHead);
        const exNote = document.createElement("p");
        exNote.textContent =
          "Shortest: Kural #" + c.shortest_kural.id + " — \"" + c.shortest_kural.tamil_text.replace(/\n/g, " / ") +
          "\" | Longest: Kural #" + c.longest_kural.id + " — \"" + c.longest_kural.tamil_text.replace(/\n/g, " / ") + "\"";
        extremesPanel.appendChild(exNote);
        factsDashboard.appendChild(extremesPanel);
      }
    } catch (err) {
      while (factsDashboard.firstChild) {
        factsDashboard.removeChild(factsDashboard.firstChild);
      }
      const errDiv = document.createElement("div");
      errDiv.className = "paper-panel status-banner is-error";
      errDiv.textContent = "Unable to load facts: " + err.message;
      factsDashboard.appendChild(errDiv);
    }
  }

  /* Navigation & Initial Boot */
  searchForm.addEventListener("submit", function (event) {
    event.preventDefault();
    clearTimeout(debounceTimer);
    runSearch(searchInput.value);
  });

  searchInput.addEventListener("input", function () {
    const val = searchInput.value;
    clearSearchBtn.hidden = val.length === 0;
    if (val.trim().length > 0) {
      chapterSelect.value = "";
    }
    clearTimeout(debounceTimer);
    debounceTimer = setTimeout(function () {
      runSearch(val);
    }, DEBOUNCE_MS);
  });

  clearSearchBtn.addEventListener("click", function () {
    searchInput.value = "";
    clearSearchBtn.hidden = true;
    searchInput.focus();
    showEmptyHome();
  });

  chapterSelect.addEventListener("change", function () {
    const selected = chapterSelect.value;
    if (!selected) {
      showEmptyHome();
      return;
    }
    searchInput.value = "";
    clearSearchBtn.hidden = true;
    loadChapterKurals(Number(selected));
  });

  randomBtn.addEventListener("click", function () {
    searchInput.value = "";
    clearSearchBtn.hidden = true;
    chapterSelect.value = "";
    loadRandomKural();
  });

  retryBtn.addEventListener("click", function () {
    if (typeof lastAction === "function") {
      lastAction();
    }
  });

  chatForm.addEventListener("submit", function (event) {
    event.preventDefault();
    sendChatMessage(chatInput.value);
  });

  clearChatBtn.addEventListener("click", function () {
    initChatWelcome();
    chatInput.focus();
  });

  promptChips.forEach(function (chip) {
    chip.addEventListener("click", function () {
      const prompt = chip.getAttribute("data-prompt") || "";
      if (prompt) {
        sendChatMessage(prompt);
      }
    });
  });

  renderJournal();
  initVoiceWelcome();
  loadOverviewFeatured();
  loadChapters();
  loadKuralById(1);
  initChatWelcome();
})();
