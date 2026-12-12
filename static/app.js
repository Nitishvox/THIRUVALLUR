(function () {
  "use strict";

  const DEBOUNCE_MS = 250;
  const FAV_STORAGE_KEY = "thirukkural_favorites_v1";
  const JOURNAL_STORAGE_KEY = "thirukkural_wellbeing_journal_v1";

  const navHome = document.getElementById("nav-home");
  const navWellbeing = document.getElementById("nav-wellbeing");
  const navFacts = document.getElementById("nav-facts");
  const navChapters = document.getElementById("nav-chapters");
  const navChat = document.getElementById("nav-chat");
  const themeBtn = document.getElementById("themeBtn");

  const viewHome = document.getElementById("view-home");
  const viewWellbeing = document.getElementById("view-wellbeing");
  const viewFacts = document.getElementById("view-facts");
  const viewChapters = document.getElementById("view-chapters");
  const viewChat = document.getElementById("view-chat");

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
  const chatLangSelect = document.getElementById("chat-lang-select");
  const chatAutoSpeak = document.getElementById("chat-auto-speak");
  const chatMicBtn = document.getElementById("chat-mic-btn");
  const promptChips = document.querySelectorAll("#chat-prompts .prompt-chip");

  /* Live Well-being Voice Agent elements */
  const wbLangSelect = document.getElementById("wb-lang-select");
  const wbVoiceBadge = document.getElementById("wb-voice-badge");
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

  /* Dark / Light Theme Toggle (honours OS preference + persists choice) */
  const THEME_STORAGE_KEY = "thirukkural_theme_v1";
  function getEffectiveTheme() {
    const explicit = document.documentElement.dataset.theme;
    if (explicit === "dark" || explicit === "light") {
      return explicit;
    }
    return window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches
      ? "dark"
      : "light";
  }
  function syncThemeButton() {
    const current = getEffectiveTheme();
    themeBtn.textContent = current === "dark" ? "☀ Light" : "☾ Dark";
  }
  (function initTheme() {
    try {
      const saved = localStorage.getItem(THEME_STORAGE_KEY);
      if (saved === "dark" || saved === "light") {
        document.documentElement.dataset.theme = saved;
      }
    } catch (_) {
      // ignore storage errors
    }
    syncThemeButton();
  })();

  themeBtn.addEventListener("click", function () {
    const nextTheme = getEffectiveTheme() === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = nextTheme;
    try {
      localStorage.setItem(THEME_STORAGE_KEY, nextTheme);
    } catch (_) {
      // ignore
    }
    syncThemeButton();
  });

  function setActiveView(view) {
    if (view !== "wellbeing" && typeof liveSessionActive !== "undefined" && liveSessionActive) {
      stopLiveSession();
    }
    if (view !== "chat" && typeof stopChatMic === "function") {
      stopChatMic();
    }
    const views = {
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

    // Read the couplet with the same play/pause engine as a reply, using the good server voice.
    const kuralSpeech = {
      lang: "ta-IN",
      ta: kural.tamil_line_1 + " " + kural.tamil_line_2,
      en: "Kural " + kural.id + ". " + kural.english_text,
    };
    const readText = function () {
      return kuralSpeech.lang.indexOf("en") === 0 ? kuralSpeech.en : kuralSpeech.ta;
    };

    const playBtn = document.createElement("button");
    playBtn.type = "button";
    playBtn.className = "play-btn card-audio-btn";
    playBtn.setAttribute("data-state", "idle");
    playBtn.setAttribute("data-speech-name", "Kural " + kural.id);
    playBtn.setAttribute("aria-label", "Play Kural " + kural.id + " aloud");
    playBtn.title = "Play";
    playBtn.innerHTML =
      '<svg class="play-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">' +
      '<path d="M8 5.2c0-.8.9-1.3 1.6-.9l9.2 6.1c.6.4.6 1.4 0 1.8l-9.2 6.1c-.7.4-1.6-.1-1.6-.9z"/>' +
      "</svg>" +
      '<svg class="pause-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">' +
      '<rect x="7" y="5" width="3.6" height="14" rx="1.3"/>' +
      '<rect x="13.4" y="5" width="3.6" height="14" rx="1.3"/>' +
      "</svg>" +
      '<span class="loading-icon" aria-hidden="true"></span>';

    speechButtonSeq += 1;
    const kuralKey = "kural-" + kural.id + "-" + speechButtonSeq;
    speechButtons.set(kuralKey, playBtn);
    updateSpeechButton(playBtn, "idle");

    playBtn.addEventListener("click", function () {
      toggleKuralSpeech(kuralKey, readText(), kuralSpeech.lang);
    });
    controls.appendChild(playBtn);

    // Let the same couplet be heard in English instead, without leaving the card.
    const langBtn = document.createElement("button");
    langBtn.type = "button";
    langBtn.className = "card-lang-btn";
    const labelCardLang = function () {
      const speakingEn = kuralSpeech.lang.indexOf("en") === 0;
      langBtn.textContent = speakingEn ? "தமிழ்" : "English";
      const title = speakingEn ? "Hear this Kural in Tamil" : "Hear this Kural in English";
      langBtn.title = title;
      langBtn.setAttribute("aria-label", title);
    };
    labelCardLang();
    langBtn.addEventListener("click", function () {
      const goingEn = kuralSpeech.lang.indexOf("en") !== 0;
      kuralSpeech.lang = goingEn ? "en-IN" : "ta-IN";
      labelCardLang();
      if (kuralKey === speechOwnerKey) {
        stopSpeaking();
      }
      toggleKuralSpeech(kuralKey, readText(), kuralSpeech.lang);
    });
    controls.appendChild(langBtn);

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

  function createReplyPlayButton(speechName) {
    const playBtn = document.createElement("button");
    playBtn.type = "button";
    playBtn.className = "reply-play-btn";
    playBtn.setAttribute("data-state", "idle");
    playBtn.setAttribute("data-speech-name", speechName || "spoken reply");
    playBtn.setAttribute("aria-label", "Play " + (speechName || "spoken reply"));
    playBtn.title = "Play";
    playBtn.innerHTML =
      '<svg class="play-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">' +
      '<path d="M8 5.2c0-.8.9-1.3 1.6-.9l9.2 6.1c.6.4.6 1.4 0 1.8l-9.2 6.1c-.7.4-1.6-.1-1.6-.9z"/>' +
      "</svg>" +
      '<svg class="pause-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">' +
      '<rect x="7" y="5" width="3.6" height="14" rx="1.3"/>' +
      '<rect x="13.4" y="5" width="3.6" height="14" rx="1.3"/>' +
      "</svg>" +
      '<span class="loading-icon" aria-hidden="true"></span>';
    return playBtn;
  }

  function appendAgentTraceRow(container, steps, modelName) {
    const cleanSteps = Array.isArray(steps) ? steps.filter(Boolean) : [];
    if (!cleanSteps.length && !modelName) {
      return;
    }
    const row = document.createElement("div");
    row.className = "agent-trace-row";
    if (modelName) {
      const mPill = document.createElement("span");
      mPill.className = "agent-step-pill";
      mPill.textContent = modelName === "local-open-corpus" ? "Corpus Engine" : modelName;
      row.appendChild(mPill);
    }
    cleanSteps.slice(0, 4).forEach(function (step) {
      const pill = document.createElement("span");
      pill.className = "agent-step-pill";
      pill.textContent = "⚙ " + step;
      row.appendChild(pill);
    });
    container.appendChild(row);
  }

  function detectPreferredLangForText(text, selectorVal) {
    if (selectorVal === "ta") {
      return "ta-IN";
    }
    if (selectorVal === "en") {
      return "en-IN";
    }
    return /[\u0B80-\u0BFF]/.test(String(text || "")) ? "ta-IN" : "en-IN";
  }

  /* ChatGPT-style Chatbot Helpers */
  function appendChatMessage(role, text, kurals, isError, meta) {
    const opts = meta || {};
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
      bubble.appendChild(textWrap);
    } else {
      renderFormattedReply(textWrap, text);
      const canSpeak = !isError && text && text !== "Thinking…";
      if (canSpeak) {
        const speakRow = document.createElement("div");
        speakRow.className = "chat-speak-row";
        const playBtn = createReplyPlayButton("chat reply");
        speechButtonSeq += 1;
        const speechKey = "chat-" + speechButtonSeq;
        speechButtons.set(speechKey, playBtn);
        updateSpeechButton(playBtn, "idle");

        const chatLang = detectPreferredLangForText(
          text,
          chatLangSelect ? chatLangSelect.value : "bi"
        );
        playBtn.addEventListener("click", function () {
          toggleKuralSpeech(speechKey, text, chatLang);
        });
        speakRow.appendChild(playBtn);
        speakRow.appendChild(textWrap);
        bubble.appendChild(speakRow);
        bubble.__speechKey = speechKey;
        bubble.__speechLang = chatLang;
        bubble.__speechText = text;

        const footer = document.createElement("div");
        footer.className = "chat-msg-footer";
        appendAgentTraceRow(footer, opts.agentSteps, opts.model);
        const copyBtn = document.createElement("button");
        copyBtn.type = "button";
        copyBtn.className = "card-action-btn";
        copyBtn.textContent = "Copy";
        copyBtn.addEventListener("click", function () {
          if (navigator.clipboard && navigator.clipboard.writeText) {
            navigator.clipboard.writeText(String(text || "")).then(function () {
              copyBtn.textContent = "Copied ✓";
              setTimeout(function () { copyBtn.textContent = "Copy"; }, 1400);
            });
          }
        });
        footer.appendChild(copyBtn);
        bubble.appendChild(footer);
      } else {
        bubble.appendChild(textWrap);
      }
    }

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
      "Vanakkam! 👋 I am here to talk with you.\n\nTap any proper prompt above, or type / speak a full sentence — in Tamil or English.\n\n• Talk normally (hello, stress, anger, sleep) → proper conversation, no Kural.\n• Ask by name or number (\"Give me a Kural on anger\", \"What is Kural 1?\", \"குறள் 305 என்ன?\") → you get that Kural with a simple explanation.\n\nYou can also say: \"Hello, how are you?\" or \"வணக்கம்! நீங்கள் எப்படி உள்ளீர்கள்?\"",
      []
    );
  }

  async function sendChatMessage(rawMessage, fromMic) {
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
    const pendingTextWrap = pendingBubble.querySelector(".chat-reply-text");
    let accumulatedReply = "";

    function finalizeChatReply(replyText, kuralsList, metaObj) {
      if (pendingBubble.parentNode === chatMessages) {
        chatMessages.removeChild(pendingBubble);
      }
      const bubble = appendChatMessage("assistant", replyText, kuralsList || [], false, metaObj);
      chatHistory.push({ role: "user", content: message });
      chatHistory.push({ role: "assistant", content: replyText });
      if (chatHistory.length > 12) {
        chatHistory = chatHistory.slice(-12);
      }
      if ((fromMic || (chatAutoSpeak && chatAutoSpeak.checked)) && bubble && bubble.__speechKey) {
        unlockReplyAudio();
        speakAgentReply(bubble.__speechText, bubble.__speechLang, function () {}, bubble.__speechKey);
      }
    }

    try {
      const resp = await fetch("/api/chat/stream", {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
        body: JSON.stringify({
          message: message,
          history: chatHistory,
        }),
      });
      if (!resp.ok || !resp.body) {
        // Fallback to non-streaming endpoint
        const data = await fetchJson("/api/chat", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ message: message, history: chatHistory }),
        });
        finalizeChatReply(data.reply, data.kurals || [], {
          model: data.model,
          agentSteps: data.agent_steps,
        });
        return;
      }

      const reader = resp.body.getReader();
      const decoder = new TextDecoder("utf-8");
      let buffer = "";
      let finalData = null;
      let streamError = null;

      while (true) {
        const { value, done } = await reader.read();
        if (done) {
          break;
        }
        buffer += decoder.decode(value, { stream: true });
        const parts = buffer.split("\n\n");
        buffer = parts.pop() || "";
        for (const part of parts) {
          const lines = part.split("\n");
          for (const line of lines) {
            const trimmedLine = line.trim();
            if (!trimmedLine.startsWith("data:")) {
              continue;
            }
            const payloadText = trimmedLine.slice(5).trim();
            if (!payloadText) {
              continue;
            }
            let evt = null;
            try {
              evt = JSON.parse(payloadText);
            } catch (_) {
              continue;
            }
            if (evt.error) {
              streamError = evt.error;
              continue;
            }
            if (evt.delta) {
              accumulatedReply += evt.delta;
              if (pendingTextWrap) {
                pendingTextWrap.textContent = accumulatedReply;
              }
            }
            if (evt.done) {
              finalData = evt;
            }
          }
        }
      }

      if (streamError) {
        throw new Error(streamError);
      }

      const finalReply = (finalData && finalData.reply) ? finalData.reply : accumulatedReply;
      const finalKurals = (finalData && Array.isArray(finalData.kurals)) ? finalData.kurals : [];
      finalizeChatReply(finalReply, finalKurals, {
        model: finalData && finalData.model,
        agentSteps: finalData && finalData.agent_steps,
      });
    } catch (err) {
      try {
        chatMessages.removeChild(pendingBubble);
      } catch (_) {
        // ignore
      }
      appendChatMessage("assistant", "Error: " + err.message, [], true);
    } finally {
      chatInput.disabled = false;
      chatSendBtn.disabled = false;
      chatInput.focus();
    }
  }

  let chatMicRec = null;
  function stopChatMic() {
    if (!chatMicRec) {
      return;
    }
    const r = chatMicRec;
    chatMicRec = null;
    if (chatMicBtn) {
      chatMicBtn.classList.remove("is-recording");
      chatMicBtn.textContent = "🎙";
    }
    try {
      r.onresult = null;
      r.onerror = null;
      r.onend = null;
      r.abort();
    } catch (_) {
      // ignore
    }
  }

  if (chatMicBtn) {
    chatMicBtn.addEventListener("click", function () {
      if (chatMicRec) {
        stopChatMic();
        return;
      }
      const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
      if (!SpeechRec) {
        appendChatMessage(
          "assistant",
          "Browser voice input is unavailable here. Try Chrome/Edge or type your question below.",
          [],
          true
        );
        return;
      }
      unlockReplyAudio();
      stopSpeaking();
      const rec = new SpeechRec();
      chatMicRec = rec;
      const sel = chatLangSelect ? chatLangSelect.value : "bi";
      rec.lang = sel === "en" ? "en-IN" : "ta-IN";
      rec.interimResults = true;
      rec.continuous = false;
      chatMicBtn.classList.add("is-recording");
      chatMicBtn.textContent = "⏹";
      let finalStr = "";
      let interimStr = "";

      rec.onresult = function (event) {
        interimStr = "";
        for (let i = event.resultIndex || 0; i < event.results.length; i++) {
          const t = (event.results[i][0] && event.results[i][0].transcript) || "";
          if (event.results[i].isFinal) {
            finalStr = (finalStr + " " + t).trim();
          } else {
            interimStr = (interimStr + " " + t).trim();
          }
        }
        chatInput.value = (finalStr + " " + interimStr).trim();
      };
      rec.onerror = function () {
        stopChatMic();
      };
      rec.onend = function () {
        const spoken = (finalStr || interimStr || chatInput.value || "").trim();
        stopChatMic();
        if (spoken) {
          sendChatMessage(spoken, true);
        }
      };
      try {
        rec.start();
      } catch (_) {
        stopChatMic();
      }
    });
  }

  navHome.addEventListener("click", function () {
    setActiveView("home");
  });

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
  let turnInFlight = false;
  let listenRetryTimer = null;
  let listenRetryCount = 0;
  let voicesCache = [];

  let speechActive = false;
  let speechRunToken = 0;
  let speechQueue = [];
  let speechQueueIndex = 0;
  let speechQueueLang = "ta-IN";
  let speechQueueVoice = null;

  // Play/pause support: one reply owns the audio at a time, and its button mirrors that state.
  let speechPaused = false;
  let speechOwnerKey = null;
  let speechUsesBrowserVoice = false;
  let speechButtonSeq = 0;
  const speechButtons = new Map();

  const FEMALE_VOICE_HINTS = /(female|woman|zira|heera|swara|kalpana|priya|jaya|rasa|hemalatha|neerja|veena|samantha|susan|karen|moira|tessa|google\s+(tamil|hindi|english))/i;
  const MALE_VOICE_HINTS = /(\bmale\b|\bman\b|ravi|valluvar|hemant|rishi|david|mark|george|daniel|alex|fred|thomas)/i;

  function voiceGenderScore(name) {
    const label = String(name || "");
    if (FEMALE_VOICE_HINTS.test(label)) {
      return 5;
    }
    if (MALE_VOICE_HINTS.test(label)) {
      return -5;
    }
    return 0;
  }

  function setOrbState(stateName) {
    if (voiceOrbContainer) {
      voiceOrbContainer.setAttribute("data-state", stateName);
    }
  }

  function refreshVoices() {
    if (!("speechSynthesis" in window)) {
      return;
    }
    try {
      const list = window.speechSynthesis.getVoices() || [];
      if (list.length) {
        voicesCache = list;
      }
    } catch (_) {
      // ignore
    }
  }

  refreshVoices();
  if ("speechSynthesis" in window) {
    try {
      if (typeof window.speechSynthesis.addEventListener === "function") {
        window.speechSynthesis.addEventListener("voiceschanged", refreshVoices);
      } else {
        window.speechSynthesis.onvoiceschanged = refreshVoices;
      }
    } catch (_) {
      // ignore
    }
  }

  function pickBestVoice(langTag) {
    refreshVoices();
    const want = String(langTag || "ta-IN").replace("_", "-").toLowerCase();
    const base = want.split("-")[0];
    let best = null;
    let bestScore = -1;

    voicesCache.forEach(function (voice) {
      const vlang = String(voice.lang || "").replace("_", "-").toLowerCase();
      let score = 0;
      if (vlang === want) {
        score += 7;
      } else if (vlang.indexOf(base + "-") === 0) {
        score += 5;
      } else if (base !== "ta" && vlang.indexOf("en") === 0) {
        score += 2;
      } else {
        return;
      }
      score += voiceGenderScore(voice.name);
      if (voice.localService) {
        score += 1;
      }
      if (score > bestScore) {
        best = voice;
        bestScore = score;
      }
    });

    if (base === "ta") {
      const tamilVoice = voicesCache.find(function (voice) {
        return String(voice.lang || "").toLowerCase().indexOf("ta") === 0;
      });
      if (!tamilVoice) {
        // No Tamil browser voice: let the free server voice (Piper female) speak.
        return null;
      }
      if (best && voiceGenderScore(best.name) < 0) {
        // A male browser voice would break the warm female companion feel.
        return null;
      }
    }
    return best || null;
  }

  function splitForSpeech(text, maxLen) {
    const clean = String(text || "")
      .replace(/```[\s\S]*?```/g, " ")
      .replace(/[*#_`>|]/g, " ")
      .replace(/[\u2600-\u27BF\uD83C-\uDBFF\uDC00-\uDFFF]/g, " ")
      .replace(/\s+/g, " ")
      .trim();
    if (!clean) {
      return [];
    }
    const limit = maxLen || 200;
    const sentences = clean.match(/[^.!?।]+[.!?।]*/g) || [clean];
    const chunks = [];
    let buffer = "";

    sentences.forEach(function (rawSentence) {
      const sentence = rawSentence.trim();
      if (!sentence) {
        return;
      }
      if ((buffer + " " + sentence).trim().length <= limit) {
        buffer = (buffer + " " + sentence).trim();
        return;
      }
      if (buffer) {
        chunks.push(buffer);
      }
      if (sentence.length <= limit) {
        buffer = sentence;
        return;
      }
      let rest = sentence;
      while (rest.length > limit) {
        let cut = rest.lastIndexOf(" ", limit);
        if (cut < Math.floor(limit * 0.55)) {
          cut = limit;
        }
        chunks.push(rest.slice(0, cut).trim());
        rest = rest.slice(cut).trim();
      }
      buffer = rest;
    });

    if (buffer) {
      chunks.push(buffer);
    }
    return chunks.filter(Boolean);
  }

  let speechWatchdogTimer = null;
  let speechKeepaliveTimer = null;

  function clearBrowserSpeechTimers() {
    if (speechWatchdogTimer) {
      clearTimeout(speechWatchdogTimer);
      speechWatchdogTimer = null;
    }
    if (speechKeepaliveTimer) {
      clearInterval(speechKeepaliveTimer);
      speechKeepaliveTimer = null;
    }
  }

  function stopSpeaking() {
    speechRunToken += 1;
    speechActive = false;
    speechPaused = false;
    speechUsesBrowserVoice = false;
    speechOwnerKey = null;
    speechQueue = [];
    speechQueueIndex = 0;
    speechQueueVoice = null;
    clearBrowserSpeechTimers();
    try {
      if ("speechSynthesis" in window) {
        window.speechSynthesis.cancel();
      }
    } catch (_) {
      // ignore
    }
    stopServerSpeech();
    setOrbState("idle");
    syncSpeechButtons();
  }

  /* ---------- Play / pause for a spoken reply ---------- */

  function updateSpeechButton(button, state) {
    if (!button) {
      return;
    }
    button.setAttribute("data-state", state);
    button.setAttribute("aria-pressed", state === "playing" ? "true" : "false");
    const label = state === "playing"
      ? "Pause"
      : (state === "paused" ? "Resume" : (state === "loading" ? "Preparing voice" : "Play"));
    const name = button.getAttribute("data-speech-name") || "spoken reply";
    button.setAttribute("aria-label", label + " " + name);
    button.title = label;
  }

  function audioElementPlaying() {
    return Boolean(
      replyAudioLoaded && replyAudioEl && !replyAudioEl.paused && !replyAudioEl.ended
    );
  }

  function syncSpeechButtons() {
    speechButtons.forEach(function (button, key) {
      if (button && button.isConnected === false) {
        speechButtons.delete(key);
        return;
      }
      let state = "idle";
      if (key === speechOwnerKey) {
        if (speechPaused) {
          state = "paused";
        } else if (audioElementPlaying()) {
          state = "playing";
        } else if (speechActive) {
          state = speechUsesBrowserVoice ? "playing" : "loading";
        }
      }
      updateSpeechButton(button, state);
    });
  }

  function pauseSpeech() {
    if (!speechOwnerKey || speechPaused) {
      return false;
    }
    if (audioElementPlaying()) {
      try {
        replyAudioEl.pause();
      } catch (_) {
        return false;
      }
      speechPaused = true;
      syncSpeechButtons();
      wbVoiceStatus.textContent = "⏸ Paused. Tap play to continue. / இடைநிறுத்தப்பட்டது.";
      return true;
    }
    if (speechSession && speechActive && !speechUsesBrowserVoice) {
      speechPaused = true;
      syncSpeechButtons();
      wbVoiceStatus.textContent = "⏸ Paused. Tap play to continue. / இடைநிறுத்தப்பட்டது.";
      return true;
    }
    if (speechActive && speechUsesBrowserVoice && "speechSynthesis" in window) {
      try {
        window.speechSynthesis.pause();
      } catch (_) {
        return false;
      }
      speechPaused = true;
      clearBrowserSpeechTimers();
      syncSpeechButtons();
      wbVoiceStatus.textContent = "⏸ Paused. Tap play to continue. / இடைநிறுத்தப்பட்டது.";
      setTimeout(function () {
        if (!speechPaused || !speechOwnerKey) {
          return;
        }
        let actuallyPaused = false;
        try {
          actuallyPaused = Boolean(window.speechSynthesis.paused);
        } catch (_) {
          // treat as unsupported
        }
        if (!actuallyPaused && speechActive) {
          stopSpeaking();
          wbVoiceStatus.textContent = "⏸ Stopped. Tap play to hear the reply again.";
        }
      }, 260);
      return true;
    }
    return false;
  }

  function resumeSpeech() {
    if (!speechOwnerKey || !speechPaused) {
      return false;
    }
    if (speechSession && !speechUsesBrowserVoice && !replyAudioLoaded) {
      speechPaused = false;
      syncSpeechButtons();
      wbVoiceStatus.textContent = "🔊 Preparing the Tamil voice…";
      return true;
    }
    if (speechSession && !speechUsesBrowserVoice && replyAudioLoaded && replyAudioEl) {
      const played = replyAudioEl.play();
      if (played && typeof played.catch === "function") {
        played.catch(function () {
          speechPaused = true;
          syncSpeechButtons();
          wbVoiceStatus.textContent = "Tap ▶ on the reply once more to hear the Tamil voice.";
        });
      }
      speechPaused = false;
      syncSpeechButtons();
      wbVoiceStatus.textContent = "🔊 Female Tamil voice…";
      return true;
    }
    if (speechUsesBrowserVoice && "speechSynthesis" in window) {
      try {
        window.speechSynthesis.resume();
      } catch (_) {
        return false;
      }
      speechPaused = false;
      syncSpeechButtons();
      wbVoiceStatus.textContent = "🔊 Speaking response…";
      return true;
    }
    return false;
  }

  function toggleKuralSpeech(key, text, langCode) {
    const content = String(text || "").trim();
    if (!content) {
      return;
    }
    if (liveSessionActive) {
      clearListenRetry();
      abortRecognition();
    }
    unlockReplyAudio();
    if (key === speechOwnerKey) {
      if (speechPaused) {
        if (resumeSpeech()) {
          return;
        }
      } else if (pauseSpeech()) {
        return;
      }
    }
    speakAgentReply(content, langCode, function () {}, key);
  }

  function toggleReplySpeech(key, text, langCode) {
    const content = String(text || "").trim();
    if (!content) {
      return;
    }
    if (liveSessionActive) {
      clearListenRetry();
      abortRecognition();
    }
    unlockReplyAudio();
    if (key === speechOwnerKey) {
      if (speechPaused) {
        if (resumeSpeech()) {
          return;
        }
      } else if (pauseSpeech()) {
        return;
      }
    }
    speakAgentReply(content, langCode, function () {
      if (liveSessionActive && wbAutoLoop.checked) {
        listenRetryCount = 0;
        startBrowserSpeechTurn();
      }
    }, key);
  }

  /* ---------- Bilingual Speech Engine (Piper Tamil Female + EN Female) ---------- */
  const SPEECH_CHUNK_CHARS = 260;

  let replyAudioEl = null;
  let replyAudioLoaded = false;
  let serverCapabilities = {
    voice_tts: false,
    voice_transcribe: false,
    chat_stream: false,
    chat: true,
    features: [],
  };
  let serverTtsAvailable = false;
  let speechSession = null;
  const ttsCache = new Map();

  const SILENT_WAV =
    "data:audio/wav;base64,UklGRiQAAABXQVZFZm10IBAAAAABAAEAQB8AAIA+AAACABAAZGF0YQAAAAA=";

  function unlockReplyAudio() {
    const audio = getReplyAudioEl();
    if (!audio || replyAudioLoaded) {
      return;
    }
    try {
      audio.muted = true;
      audio.src = SILENT_WAV;
      const started = audio.play();
      if (started && typeof started.then === "function") {
        started.then(function () {
          if (!speechActive) {
            audio.pause();
            audio.currentTime = 0;
          }
          audio.muted = false;
        }).catch(function () {
          audio.muted = false;
        });
      } else {
        audio.muted = false;
      }
    } catch (_) {
      // ignore
    }
  }

  function serverTtsFor(langCode) {
    return String(langCode || "").toLowerCase().indexOf("ta") === 0;
  }

  function serverSpeechText(text) {
    return splitForSpeech(text, 900).join(" ");
  }

  function getReplyAudioEl() {
    if (replyAudioEl) {
      return replyAudioEl;
    }
    let audio;
    try {
      audio = new Audio();
    } catch (_) {
      return null;
    }
    audio.preload = "auto";
    audio.setAttribute("playsinline", "");
    audio.addEventListener("ended", function () {
      // The silent priming WAV is not a speech segment and must not advance a reply.
      if (!replyAudioLoaded || !speechSession) {
        return;
      }
      const session = speechSession;
      if (session.token !== speechRunToken) {
        return;
      }
      playSessionChunk(session.index + 1);
    });
    replyAudioEl = audio;
    return audio;
  }

  const TA_ONES = [
    "பூஜ்யம்", "ஒன்று", "இரண்டு", "மூன்று", "நான்கு", "ஐந்து", "ஆறு", "ஏழு", "எட்டு", "ஒன்பது",
    "பத்து", "பதினொன்று", "பன்னிரண்டு", "பதின்மூன்று", "பதினான்கு", "பதினைந்து",
    "பதினாறு", "பதினேழு", "பதினெட்டு", "பத்தொன்பது"
  ];
  const TA_TENS = {
    2: ["இருபது", "இருபத்து"], 3: ["முப்பது", "முப்பத்து"], 4: ["நாற்பது", "நாற்பத்து"],
    5: ["ஐம்பது", "ஐம்பத்து"], 6: ["அறுபது", "அறுபத்து"], 7: ["எழுபது", "எழுபத்து"],
    8: ["எண்பது", "எண்பத்து"], 9: ["தொண்ணூறு", "தொண்ணூற்று"],
  };
  const TA_HUNDREDS = {
    1: ["நூறு", "நூற்று"], 2: ["இருநூறு", "இருநூற்று"], 3: ["முன்னூறு", "முன்னூற்று"],
    4: ["நானூறு", "நானூற்று"], 5: ["ஐந்நூறு", "ஐந்நூற்று"], 6: ["அறுநூறு", "அறுநூற்று"],
    7: ["எழுநூறு", "எழுநூற்று"], 8: ["எண்ணூறு", "எண்ணூற்று"], 9: ["தொள்ளாயிரம்", "தொள்ளாயிரத்து"],
  };
  const TA_THOUSANDS = {
    1: ["ஆயிரம்", "ஆயிரத்து"], 2: ["இரண்டாயிரம்", "இரண்டாயிரத்து"], 3: ["மூவாயிரம்", "மூவாயிரத்து"],
    4: ["நான்காயிரம்", "நான்காயிரத்து"], 5: ["ஐந்தாயிரம்", "ஐந்தாயிரத்து"], 6: ["ஆறாயிரம்", "ஆறாயிரத்து"],
    7: ["ஏழாயிரம்", "ஏழாயிரத்து"], 8: ["எட்டாயிரம்", "எட்டாயிரத்து"], 9: ["ஒன்பதாயிரம்", "ஒன்பதாயிரத்து"],
  };

  function tamilNumberWordsJs(val) {
    const n = parseInt(val, 10);
    if (isNaN(n) || n < 0 || n > 9999) {
      return String(val);
    }
    if (n < 20) {
      return TA_ONES[n];
    }
    if (n < 100) {
      const t = Math.floor(n / 10);
      const r = n % 10;
      return r === 0 ? TA_TENS[t][0] : (TA_TENS[t][1] + " " + TA_ONES[r]);
    }
    if (n < 1000) {
      const h = Math.floor(n / 100);
      const r = n % 100;
      return r === 0 ? TA_HUNDREDS[h][0] : (TA_HUNDREDS[h][1] + " " + tamilNumberWordsJs(r));
    }
    const th = Math.floor(n / 1000);
    const r = n % 1000;
    return r === 0 ? TA_THOUSANDS[th][0] : (TA_THOUSANDS[th][1] + " " + tamilNumberWordsJs(r));
  }

  /* Every character sent to the Tamil Piper voice must be Tamil, or Piper garbles it. */
  function tamilSpeechGuard(text) {
    return String(text || "")
      .replace(/[A-Za-z]+\.?\s*#?\d*/g, " ")
      .replace(/\d+/g, function (d) { return " " + tamilNumberWordsJs(d) + " "; })
      .replace(/\s+/g, " ")
      .trim();
  }

  /* Split mixed Tamil + English text into per-language segments so Tamil TTS never struggles on English words. */
  function splitBilingualSpeech(text, primaryLang) {
    const clean = String(text || "")
      .replace(/```[\s\S]*?```/g, " ")
      .replace(/[*#_`>|]/g, " ")
      .replace(/[\u2600-\u27BF\uD83C-\uDBFF\uDC00-\uDFFF]/g, " ")
      .replace(/—|–/g, ", ")
      // Smooth Tanglish hyphenated case suffixes like "office-ல்" or "meeting-க்கு"
      .replace(/([A-Za-z]+)-([\u0B80-\u0BFF]+)/g, function (_, enWord, taSuffix) {
        const suffixMap = { "ல்": "இல்", "ல": "ல", "க்கு": "க்கு", "ஆ": "ஆ", "ஓட": "ஓட" };
        return enWord + " " + (suffixMap[taSuffix] || taSuffix);
      })
      .replace(/\s+/g, " ")
      .trim();
    if (!clean) {
      return [];
    }

    const hasTa = /[\u0B80-\u0BFF]/.test(clean);
    const hasEn = /[A-Za-z]/.test(clean);
    const defaultLang = String(primaryLang || "ta-IN").toLowerCase().indexOf("en") === 0 ? "en-IN" : "ta-IN";

    if (hasTa && !hasEn) {
      return splitForSpeech(clean.replace(/\d+/g, function (d) {
        return tamilNumberWordsJs(d);
      }), SPEECH_CHUNK_CHARS).map(function (c) {
        return { lang: "ta-IN", text: c };
      });
    }
    if (hasEn && !hasTa) {
      return splitForSpeech(clean, 200).map(function (c) {
        return { lang: "en-IN", text: c };
      });
    }

    const tokenRe = /[\u0B80-\u0BFF][\u0B80-\u0BFF\u200C\u200D]*|[A-Za-z]+(?:'[A-Za-z]+)?|\d+|[^\w\s]+|\s+/g;
    const rawSegs = [];
    let curLang = null;
    let curParts = [];

    function flushSeg() {
      if (!curLang || !curParts.length) {
        curLang = null;
        curParts = [];
        return;
      }
      let segText = curParts.join("").replace(/\s+/g, " ").replace(/^[,;:\-\s]+/, "").trim();
      if (segText && /[\u0B80-\u0BFFA-Za-z0-9]/.test(segText)) {
        if (curLang === "ta-IN") {
          segText = segText.replace(/\d+/g, function (d) {
            return tamilNumberWordsJs(d);
          });
        }
        rawSegs.push({ lang: curLang, text: segText });
      }
      curLang = null;
      curParts = [];
    }

    const matches = clean.match(tokenRe) || [clean];
    for (let i = 0; i < matches.length; i++) {
      const tok = matches[i];
      let tokLang = null;
      if (/^[\u0B80-\u0BFF]/.test(tok)) {
        tokLang = "ta-IN";
      } else if (/^[A-Za-z]/.test(tok)) {
        tokLang = "en-IN";
      } else if (/^\d+$/.test(tok)) {
        tokLang = curLang || defaultLang;
      } else {
        if (curParts.length) {
          curParts.push(tok);
        }
        continue;
      }
      if (!curLang) {
        curLang = tokLang;
        curParts.push(tok);
      } else if (tokLang === curLang) {
        curParts.push(tok);
      } else {
        flushSeg();
        curLang = tokLang;
        curParts.push(tok);
      }
    }
    flushSeg();

    const finalChunks = [];
    rawSegs.forEach(function (seg) {
      const limit = seg.lang === "ta-IN" ? SPEECH_CHUNK_CHARS : 200;
      splitForSpeech(seg.text, limit).forEach(function (part) {
        finalChunks.push({ lang: seg.lang, text: part });
      });
    });
    return finalChunks;
  }

  /* Download one piece of the Tamil voice; resolves to a playable object URL. */
  function prefetchTtsAudio(text, langCode) {
    const lang = langCode || (wbLangSelect.value === "en" ? "en-IN" : "ta-IN");
    const content = serverTtsFor(lang) ? tamilSpeechGuard(text) : String(text || "").trim();
    if (!content || !serverTtsFor(lang) || !serverTtsAvailable) {
      return null;
    }
    const key = lang + "|" + content;
    const existing = ttsCache.get(key);
    if (existing) {
      return existing;
    }
    const entry = { status: "loading", url: null, engine: "" };
    entry.promise = fetch("/api/voice/tts", {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "audio/wav" },
      body: JSON.stringify({ text: content, engine: "auto" }),
    })
      .then(function (resp) {
        if (!resp.ok) {
          throw new Error("TTS HTTP " + resp.status);
        }
        entry.engine = (resp.headers && resp.headers.get("X-TTS-Engine")) || "Tamil female voice";
        return resp.blob();
      })
      .then(function (blob) {
        if (!blob || !blob.size) {
          throw new Error("Empty TTS audio");
        }
        entry.url = URL.createObjectURL(blob);
        entry.status = "ready";
        return entry.url;
      })
      .catch(function (err) {
        entry.status = "error";
        entry.error = err;
        if (String((err && err.message) || "").indexOf("TTS HTTP") === 0) {
          serverTtsAvailable = false;
          window.setTimeout(function () {
            serverTtsAvailable = !!(serverCapabilities && serverCapabilities.voice_tts);
          }, 20000);
        }
        throw err;
      });
    entry.promise.catch(function () {});
    ttsCache.set(key, entry);
    return entry;
  }

  function stopServerSpeech() {
    speechSession = null;
    if (!replyAudioEl) {
      return;
    }
    try {
      replyAudioEl.pause();
    } catch (_) {
      // ignore
    }
  }

  function abandonServerSpeech() {
    speechSession = null;
    speechActive = false;
    speechPaused = false;
    speechUsesBrowserVoice = false;
    clearBrowserSpeechTimers();
    setOrbState("idle");
    syncSpeechButtons();
  }

  function finishServerSpeech() {
    const session = speechSession;
    abandonServerSpeech();
    if (session && typeof session.finish === "function") {
      session.finish();
    }
  }

  function speakSegmentWithBrowser(segText, langTag, sessionToken, onSegmentDone) {
    if (!("speechSynthesis" in window)) {
      onSegmentDone();
      return;
    }
    const voice = pickBestVoice(langTag);
    try {
      window.speechSynthesis.cancel();
      if (typeof window.speechSynthesis.resume === "function") {
        window.speechSynthesis.resume();
      }
    } catch (_) {
      // ignore
    }

    speechUsesBrowserVoice = true;
    speechActive = true;
    speechPaused = false;
    setOrbState("speaking");
    syncSpeechButtons();
    wbVoiceStatus.textContent = voice
      ? "🔊 Speaking (" + langTag + ") · " + voice.name
      : "🔊 Speaking (" + langTag + ")…";

    const utterance = new SpeechSynthesisUtterance(segText);
    utterance.lang = langTag;
    if (voice) {
      utterance.voice = voice;
    }
    utterance.rate = langTag.indexOf("ta") === 0 ? 0.98 : 1.0;
    utterance.pitch = 1.04;
    utterance.volume = 1;

    let doneCalled = false;
    function finishSeg() {
      if (doneCalled) {
        return;
      }
      doneCalled = true;
      clearBrowserSpeechTimers();
      if (sessionToken === speechRunToken) {
        onSegmentDone();
      }
    }

    utterance.onend = finishSeg;
    utterance.onerror = function (event) {
      const code = event && event.error ? event.error : "";
      if (code === "canceled" || code === "interrupted") {
        clearBrowserSpeechTimers();
        return;
      }
      finishSeg();
    };

    // Chrome/Edge keepalive & anti-hang watchdog so speech never stalls silently.
    clearBrowserSpeechTimers();
    speechKeepaliveTimer = setInterval(function () {
      if (sessionToken !== speechRunToken || speechPaused) {
        return;
      }
      try {
        if (window.speechSynthesis.speaking && !window.speechSynthesis.paused) {
          window.speechSynthesis.pause();
          window.speechSynthesis.resume();
        }
      } catch (_) {
        // ignore
      }
    }, 9500);
    const maxWaitMs = Math.max(8000, segText.length * 140);
    speechWatchdogTimer = setTimeout(finishSeg, maxWaitMs);

    try {
      window.speechSynthesis.speak(utterance);
    } catch (_) {
      finishSeg();
    }
  }

  function playSessionChunk(index) {
    const session = speechSession;
    if (!session || session.token !== speechRunToken) {
      return;
    }
    if (index >= session.segments.length) {
      finishServerSpeech();
      return;
    }
    session.index = index;
    const seg = session.segments[index];

    // Prefetch upcoming Tamil server WAV segments so bilingual switching is instant.
    for (let ahead = index + 1; ahead < Math.min(index + 3, session.segments.length); ahead++) {
      if (session.segments[ahead].lang === "ta-IN" && serverTtsAvailable) {
        prefetchTtsAudio(session.segments[ahead].text, "ta-IN");
      }
    }

    if (seg.lang === "en-IN" || !serverTtsAvailable) {
      speakSegmentWithBrowser(seg.text, seg.lang, session.token, function () {
        playSessionChunk(index + 1);
      });
      return;
    }

    const entry = prefetchTtsAudio(seg.text, "ta-IN");
    if (!entry) {
      speakSegmentWithBrowser(seg.text, seg.lang, session.token, function () {
        playSessionChunk(index + 1);
      });
      return;
    }
    speechActive = true;
    speechUsesBrowserVoice = false;
    syncSpeechButtons();

    const start = function (url) {
      if (!speechSession || speechSession.token !== speechRunToken) {
        return;
      }
      if (!url) {
        speakSegmentWithBrowser(seg.text, seg.lang, session.token, function () {
          playSessionChunk(index + 1);
        });
        return;
      }
      const audio = getReplyAudioEl();
      if (!audio) {
        speakSegmentWithBrowser(seg.text, seg.lang, session.token, function () {
          playSessionChunk(index + 1);
        });
        return;
      }
      try {
        audio.src = url;
        audio.currentTime = 0;
      } catch (_) {
        speakSegmentWithBrowser(seg.text, seg.lang, session.token, function () {
          playSessionChunk(index + 1);
        });
        return;
      }
      replyAudioLoaded = true;
      speechUsesBrowserVoice = false;
      if (speechPaused) {
        syncSpeechButtons();
        wbVoiceStatus.textContent = "⏸ Paused. Tap play to continue. / இடைநிறுத்தப்பட்டது.";
        return;
      }
      speechPaused = false;
      wbVoiceStatus.textContent = "🔊 Female Tamil voice · " + (entry.engine || "Piper");
      const started = audio.play();
      syncSpeechButtons();
      if (started && typeof started.catch === "function") {
        started.then(function () {
          if (speechSession && speechSession.token === session.token && speechPaused) {
            audio.pause();
          }
          syncSpeechButtons();
        });
        started.catch(function () {
          if (!speechSession || speechSession.token !== speechRunToken) {
            return;
          }
          speechActive = false;
          speechPaused = true;
          setOrbState("idle");
          syncSpeechButtons();
          wbVoiceStatus.textContent =
            "Tap ▶ on the reply to hear the Tamil voice. / மீண்டும் அழுத்துங்கள்.";
        });
      }
    };

    if (entry.status === "ready" && entry.url) {
      start(entry.url);
      return;
    }
    wbVoiceStatus.textContent =
      index === 0 ? "🔊 Preparing the free Tamil female voice…" : "🔊 Continuing the Tamil voice…";
    entry.promise.then(start).catch(function () {
      if (!speechSession || speechSession.token !== speechRunToken) {
        return;
      }
      speakSegmentWithBrowser(seg.text, seg.lang, session.token, function () {
        playSessionChunk(index + 1);
      });
    });
  }

  function speakAgentReply(text, langCode, onDone, ownerKey) {
    const content = String(text || "").trim();
    const after = typeof onDone === "function" ? onDone : function () {};
    const finish = function () {
      if (!speechActive && !audioElementPlaying()) {
        setOrbState("idle");
      }
      if (ownerKey && ownerKey === speechOwnerKey) {
        speechOwnerKey = null;
        speechPaused = false;
      }
      syncSpeechButtons();
      after();
    };
    if (!content) {
      finish();
      return;
    }
    stopSpeaking();
    speechOwnerKey = ownerKey || null;
    speechPaused = false;
    const lang = langCode || (wbLangSelect.value === "en" ? "en-IN" : "ta-IN");
    const segments = splitBilingualSpeech(content, lang);
    if (!segments.length) {
      finish();
      return;
    }

    const token = speechRunToken + 1;
    speechRunToken = token;
    speechSession = { segments: segments, index: 0, lang: lang, token: token, finish: finish };
    speechActive = true;
    speechPaused = false;
    speechUsesBrowserVoice = segments[0].lang !== "ta-IN" || !serverTtsAvailable;
    setOrbState("speaking");
    syncSpeechButtons();
    playSessionChunk(0);
  }

  function appendVoiceTurn(
    role,
    text,
    kurals,
    metaLabel,
    isError,
    spokenText,
    spokenLang,
    autoSpeak,
    spokenTracks,
    agentSteps,
    bilingualText
  ) {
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
      bubble.appendChild(textWrap);
    } else {
      renderFormattedReply(textWrap, text);
    }

    const canSpeak = role === "assistant" && !isError && text && text !== "Thinking…";
    if (canSpeak) {
      const speakRow = document.createElement("div");
      speakRow.className = "chat-speak-row";
      const playBtn = createReplyPlayButton("spoken reply");

      const speech = {
        text: spokenText || text,
        bilingual: bilingualText || spokenText || text,
        lang: spokenLang || (wbLangSelect.value === "en" ? "en-IN" : "ta-IN"),
        tracks: spokenTracks && typeof spokenTracks === "object" ? spokenTracks : null,
      };

      // Honour the selected language track; in Tamil/Bilingual mode preserve English segments
      // so splitBilingualSpeech routes them cleanly to the English female voice.
      const currentSpeech = function () {
        const tracks = speech.tracks;
        const wantEn = String(speech.lang || "").toLowerCase().indexOf("en") === 0;
        if (wantEn && tracks && tracks.en) {
          return tracks.en;
        }
        if (!wantEn) {
          if (speech.bilingual && /[\u0B80-\u0BFF]/.test(speech.bilingual)) {
            return speech.bilingual;
          }
          if (tracks && tracks.ta) {
            return tracks.ta;
          }
        }
        return speech.text;
      };

      if (autoSpeak !== false) {
        const segs = splitBilingualSpeech(currentSpeech(), speech.lang);
        const firstTa = segs.find(function (s) { return s.lang === "ta-IN"; });
        if (firstTa) {
          prefetchTtsAudio(firstTa.text, "ta-IN");
        }
      }
      speechButtonSeq += 1;
      const speechKey = "reply-" + speechButtonSeq;
      speechButtons.set(speechKey, playBtn);
      updateSpeechButton(playBtn, "idle");

      playBtn.addEventListener("click", function () {
        toggleReplySpeech(speechKey, currentSpeech(), speech.lang);
      });

      speakRow.appendChild(playBtn);

      if (speech.tracks && speech.tracks.ta && speech.tracks.en && speech.tracks.ta !== speech.tracks.en) {
        const langBtn = document.createElement("button");
        langBtn.type = "button";
        langBtn.className = "reply-lang-btn";
        const labelFor = function (speakingEn) {
          langBtn.textContent = speakingEn ? "தமிழ்" : "English";
          const title = speakingEn ? "Hear this reply in Tamil" : "Hear this reply in English";
          langBtn.title = title;
          langBtn.setAttribute("aria-label", title);
        };
        const startsEn = String(speech.lang || "").toLowerCase().indexOf("en") === 0;
        labelFor(startsEn);
        langBtn.addEventListener("click", function () {
          const goingEn = String(speech.lang || "").toLowerCase().indexOf("en") !== 0;
          speech.lang = goingEn ? "en-IN" : "ta-IN";
          labelFor(goingEn);
          const nextText = currentSpeech();
          const segs = splitBilingualSpeech(nextText, speech.lang);
          const firstTa = segs.find(function (s) { return s.lang === "ta-IN"; });
          if (firstTa) {
            prefetchTtsAudio(firstTa.text, "ta-IN");
          }
          if (speechKey === speechOwnerKey) {
            stopSpeaking();
          }
          toggleReplySpeech(speechKey, nextText, speech.lang);
        });
        speakRow.appendChild(langBtn);
      }
      speakRow.appendChild(textWrap);
      bubble.appendChild(speakRow);
      if (Array.isArray(agentSteps) && agentSteps.length) {
        appendAgentTraceRow(bubble, agentSteps, null);
      }
      bubble.__speechKey = speechKey;
    } else if (role !== "user") {
      bubble.appendChild(textWrap);
    }

    voiceThread.appendChild(bubble);
    voiceThread.scrollTop = voiceThread.scrollHeight;
    return bubble;
  }

  function clearSpeechCache() {
    // Detach the element first so revoking URLs cannot interrupt a clip that is still loaded.
    speechSession = null;
    if (replyAudioEl) {
      try {
        replyAudioEl.pause();
        replyAudioEl.removeAttribute("src");
        replyAudioEl.load();
      } catch (_) {
        // ignore
      }
    }
    replyAudioLoaded = false;
    ttsCache.forEach(function (entry) {
      if (entry.url) {
        try {
          URL.revokeObjectURL(entry.url);
        } catch (_) {
          // ignore
        }
      }
    });
    ttsCache.clear();
    // Do NOT reset serverTtsAvailable here: it is owned by the capability
    // check (loadServerCapabilities) so the production server can never
    // silently gain a server voice it does not have.
  }

  // Browser capability check: ask /api/health BEFORE showing voice/chat buttons.
  // Anything the current server cannot serve is hidden, not left to break.
  async function loadServerCapabilities() {
    try {
      const resp = await fetch("/api/health", { headers: { Accept: "application/json" } });
      if (!resp.ok) {
        throw new Error("Health check failed: " + resp.status);
      }
      const data = await resp.json();
      const features = Array.isArray(data.features) ? data.features : [];
      const has = function (name) {
        return features.indexOf(name) !== -1;
      };
      serverCapabilities = {
        voice_tts: has("voice_tts") || has("piper_tts"),
        voice_transcribe: has("voice_transcribe"),
        chat_stream: has("chat_stream"),
        chat: has("chat"),
        features: features,
      };
      serverTtsAvailable = !!(
        serverCapabilities.voice_tts &&
        (data.server_tts_available === undefined || data.server_tts_available)
      );
      if (wbVoiceBadge) {
        if (serverTtsAvailable) {
          wbVoiceBadge.textContent = "🔊 Piper TA + EN Female";
        } else {
          wbVoiceBadge.textContent = "🔊 Browser Female Voices";
        }
      }
      // WAV record/upload needs server-side transcription (IndicConformer).
      // On the Rust production server that feature does not exist, so hide
      // the buttons instead of letting them fail. The live browser voice
      // button (wb-live-session-btn) is client-side and always stays.
      if (!serverCapabilities.voice_transcribe) {
        if (wbWavRecBtn) {
          wbWavRecBtn.style.display = "none";
        }
        if (wbWavFile) {
          wbWavFile.style.display = "none";
          const wavLabel =
            wbWavFile.labels && wbWavFile.labels[0]
              ? wbWavFile.labels[0]
              : document.querySelector('label[for="wb-wav-file"]');
          if (wavLabel) {
            wavLabel.style.display = "none";
          }
        }
      }
    } catch (err) {
      // Unknown server: safe defaults — browser voice only, no WAV controls.
      serverTtsAvailable = false;
      if (wbVoiceBadge) {
        wbVoiceBadge.textContent = "🔊 Browser Female Voices";
      }
      if (wbWavRecBtn) {
        wbWavRecBtn.style.display = "none";
      }
      if (wbWavFile) {
        wbWavFile.style.display = "none";
        const wavLabel =
          wbWavFile.labels && wbWavFile.labels[0]
            ? wbWavFile.labels[0]
            : document.querySelector('label[for="wb-wav-file"]');
        if (wavLabel) {
          wavLabel.style.display = "none";
        }
      }
    }
  }

  function initVoiceWelcome() {
    while (voiceThread.firstChild) {
      voiceThread.removeChild(voiceThread.firstChild);
    }
    speechButtons.clear();
    clearSpeechCache();
    voiceHistory = [];
    appendVoiceTurn(
      "assistant",
      "வணக்கம்! Vanakkam! I am your live Thirukkural Well-being Voice Agent. Press **Start Live Voice Conversation**, then just speak — I listen again automatically after each answer. Tap the orb any time to interrupt me, or type below.",
      [],
      "Ready",
      false,
      null,
      null,
      false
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
    if (!message || turnInFlight) {
      return;
    }
    turnInFlight = true;
    clearListenRetry();
    abortRecognition();
    stopSpeaking();
    wbSubmitBtn.disabled = true;
    appendVoiceTurn("user", message, []);
    wellbeingInput.value = "";
    setOrbState("thinking");
    wbVoiceStatus.textContent = "✨ Reflecting with the Thirukkural…";
    const pending = appendVoiceTurn("assistant", "Thinking…", [], "LLM");
    let failed = false;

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
      if (pending.parentNode === voiceThread) {
        voiceThread.removeChild(pending);
      }
      lastWellbeingResult = {
        title_ta: data.theme || "நலவாழ்வு",
        title_en: "Voice Guidance",
        practice_en: data.spoken_reply || data.reply,
        kurals: data.kurals || [],
      };
      const bilingualReply = data.spoken_bilingual || data.spoken_reply || data.reply;
      appendVoiceTurn(
        "assistant",
        data.reply,
        data.kurals || [],
        data.model || "local-open-corpus",
        false,
        data.spoken_reply || data.reply,
        data.spoken_lang,
        true,
        data.spoken_tracks || null,
        data.agent_steps || null,
        bilingualReply
      );
      const replyBubble = voiceThread.lastElementChild;

      voiceHistory.push({ role: "user", content: message });
      voiceHistory.push({ role: "assistant", content: data.reply });
      if (voiceHistory.length > 10) {
        voiceHistory = voiceHistory.slice(-10);
      }

      const spokenText = bilingualReply;
      speakAgentReply(spokenText, data.spoken_lang, function () {
        if (liveSessionActive && wbAutoLoop.checked) {
          listenRetryCount = 0;
          startBrowserSpeechTurn();
          return;
        }
        if (liveSessionActive) {
          wbVoiceStatus.textContent = "Turn complete. Tap the orb to speak again.";
        } else {
          wbVoiceStatus.textContent = "Turn complete. Tap Start Live Voice Conversation to talk again.";
        }
        setOrbState("idle");
      }, replyBubble && replyBubble.__speechKey);
    } catch (err) {
      if (pending.parentNode === voiceThread) {
        voiceThread.removeChild(pending);
      }
      setOrbState("idle");
      appendVoiceTurn("assistant", "Error: " + err.message, [], "Error", true);
      wbVoiceStatus.textContent = "Voice turn error: " + err.message + " — trying to listen again in a moment.";
      failed = true;
    } finally {
      turnInFlight = false;
      wbSubmitBtn.disabled = false;
    }
    if (failed) {
      scheduleListenRetry(1800);
    }
  }

  function clearListenRetry() {
    if (listenRetryTimer) {
      clearTimeout(listenRetryTimer);
      listenRetryTimer = null;
    }
  }

  function abortRecognition() {
    if (!speechRec) {
      return;
    }
    const rec = speechRec;
    speechRec = null;
    try {
      rec.onresult = null;
      rec.onend = null;
      rec.onerror = null;
      rec.abort();
    } catch (_) {
      // ignore
    }
  }

  function scheduleListenRetry(delayHint) {
    if (!liveSessionActive || !wbAutoLoop.checked || turnInFlight) {
      setOrbState("idle");
      return;
    }
    listenRetryCount += 1;
    if (listenRetryCount > 7) {
      liveSessionActive = false;
      wbLiveSessionBtn.classList.remove("is-recording");
      wbLiveSessionBtn.textContent = "🎙 Start Live Voice Conversation";
      setOrbState("idle");
      wbVoiceStatus.textContent = "Still here whenever you are ready. Tap Start Live Voice Conversation to continue. / தயாராக இருந்தால் தொடங்குங்கள்.";
      return;
    }
    clearListenRetry();
    const baseDelay = typeof delayHint === "number" ? delayHint : 500 * listenRetryCount;
    listenRetryTimer = setTimeout(function () {
      listenRetryTimer = null;
      if (liveSessionActive && !speechRec && !speechActive && !turnInFlight) {
        startBrowserSpeechTurn();
      }
    }, Math.min(baseDelay, 4000));
  }

  function startBrowserSpeechTurn() {
    if (!liveSessionActive || speechRec || speechActive || turnInFlight) {
      return;
    }
    const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRec) {
      liveSessionActive = false;
      wbLiveSessionBtn.classList.remove("is-recording");
      wbLiveSessionBtn.textContent = "🎙 Start Live Voice Conversation";
      wbVoiceStatus.textContent = "Live speech recognition is not available in this browser. Use the WAV recorder below, or type in the box.";
      return;
    }
    clearListenRetry();
    const rec = new SpeechRec();
    speechRec = rec;
    const langTag = wbLangSelect.value === "en" ? "en-IN" : "ta-IN";
    rec.lang = langTag;
    rec.interimResults = true;
    rec.continuous = true;
    rec.maxAlternatives = 1;
    setOrbState("listening");
    wbVoiceStatus.textContent = "🎙 Listening (" + langTag + ")… பேசுங்கள் — take your time.";

    let finalText = "";
    let interimText = "";
    let submitted = false;
    let silenceTimer = null;
    let turnTimer = null;

    function cleanupTimers() {
      if (silenceTimer) {
        clearTimeout(silenceTimer);
        silenceTimer = null;
      }
      if (turnTimer) {
        clearTimeout(turnTimer);
        turnTimer = null;
      }
    }

    function submitTranscript() {
      if (submitted) {
        return;
      }
      const text = (finalText || interimText).replace(/\s+/g, " ").trim();
      if (!text) {
        return;
      }
      submitted = true;
      cleanupTimers();
      if (speechRec === rec) {
        speechRec = null;
      }
      try {
        rec.abort();
      } catch (_) {
        // ignore
      }
      runVoiceAgentTurn(text, null);
    }

    function armSilenceTimer(delay) {
      if (silenceTimer) {
        clearTimeout(silenceTimer);
      }
      silenceTimer = setTimeout(function () {
        silenceTimer = null;
        submitTranscript();
      }, delay);
    }

    rec.onresult = function (event) {
      if (submitted) {
        return;
      }
      listenRetryCount = 0;
      interimText = "";
      let finalChanged = false;
      const start = typeof event.resultIndex === "number" ? event.resultIndex : 0;
      for (let i = start; i < event.results.length; i++) {
        const result = event.results[i];
        const alt = result && result[0];
        const transcript = alt && alt.transcript ? String(alt.transcript) : "";
        if (!transcript) {
          continue;
        }
        if (result.isFinal) {
          finalText = (finalText + " " + transcript).replace(/\s+/g, " ").trim();
          finalChanged = true;
        } else {
          interimText = (interimText + " " + transcript).replace(/\s+/g, " ").trim();
        }
      }
      const shown = (finalText + " " + interimText).replace(/\s+/g, " ").trim();
      if (shown) {
        wellbeingInput.value = shown;
      }
      // Submit after a natural pause: quick when a phrase is final, patient while still speaking.
      armSilenceTimer(finalChanged ? 1350 : 2800);
      if (shown) {
        wbVoiceStatus.textContent = "🎙 Listening… “" + shown.slice(-90) + "”";
      }
    };

    rec.onerror = function (event) {
      const code = event && event.error ? event.error : "unknown";
      if (code === "aborted" || submitted) {
        return;
      }
      if (code === "not-allowed" || code === "service-not-allowed" || code === "audio-capture") {
        liveSessionActive = false;
        wbLiveSessionBtn.classList.remove("is-recording");
        wbLiveSessionBtn.textContent = "🎙 Start Live Voice Conversation";
        cleanupTimers();
        setOrbState("idle");
        wbVoiceStatus.textContent = code === "audio-capture"
          ? "No microphone was found. Connect a mic, upload a .WAV, or type below."
          : "Microphone access is blocked. Allow mic permission for this site, then start again. Live speech also needs HTTPS or localhost.";
        return;
      }
      if (code === "no-speech") {
        return;
      }
      if (code === "network") {
        cleanupTimers();
        wbVoiceStatus.textContent = "The browser's speech service could not be reached. Check your connection, or use the WAV recorder / type below.";
        return;
      }
      if (code === "language-not-supported" || code === "bad-grammar") {
        cleanupTimers();
        wbVoiceStatus.textContent = "This browser cannot recognize " + langTag + " live. Try English, the WAV recorder, or type below.";
        return;
      }
      cleanupTimers();
      wbVoiceStatus.textContent = "Mic status: " + code;
    };

    rec.onend = function () {
      cleanupTimers();
      if (speechRec === rec) {
        speechRec = null;
      }
      if (submitted || turnInFlight) {
        return;
      }
      if (!liveSessionActive) {
        setOrbState("idle");
        return;
      }
      const text = (finalText || interimText).replace(/\s+/g, " ").trim();
      if (text) {
        submitTranscript();
        return;
      }
      wbVoiceStatus.textContent = "I didn't catch that. Listen again in a moment… / மீண்டும் சொல்லுங்கள்.";
      scheduleListenRetry();
    };

    try {
      rec.start();
    } catch (_) {
      if (speechRec === rec) {
        speechRec = null;
      }
      scheduleListenRetry();
      return;
    }

    turnTimer = setTimeout(function () {
      if (!submitted) {
        submitTranscript();
      }
    }, 22000);
  }

  function stopLiveSession() {
    liveSessionActive = false;
    clearListenRetry();
    abortRecognition();
    stopSpeaking();
    setOrbState("idle");
    wbLiveSessionBtn.classList.remove("is-recording");
    wbLiveSessionBtn.textContent = "🎙 Start Live Voice Conversation";
    wbVoiceStatus.textContent = "Live voice session paused. / நிறுத்தப்பட்டது.";
  }

  function startLiveSession() {
    if (liveSessionActive) {
      return;
    }
    const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRec) {
      wbVoiceStatus.textContent = "This browser can't listen live. Try Chrome or Edge, or use '⏺ Record 16kHz WAV' or the text box below.";
      setOrbState("idle");
      return;
    }
    liveSessionActive = true;
    listenRetryCount = 0;
    wbLiveSessionBtn.classList.add("is-recording");
    wbLiveSessionBtn.textContent = "⏹ Stop Live Voice Session";
    stopSpeaking();
    const langTag = wbLangSelect.value === "en" ? "en-IN" : "ta-IN";
    const greeting = langTag === "en-IN"
      ? "Vanakkam! I am listening. How are you feeling today?"
      : "வணக்கம்! நான் கேட்கிறேன். இன்று எப்படி இருக்கிறது?";
    speakAgentReply(greeting, langTag, function () {
      if (liveSessionActive) {
        startBrowserSpeechTurn();
      }
    });
  }

  wbLiveSessionBtn.addEventListener("click", function () {
    unlockReplyAudio();
    if (liveSessionActive) {
      stopLiveSession();
    } else {
      startLiveSession();
    }
  });

  if (voiceOrbContainer) {
    voiceOrbContainer.setAttribute("role", "button");
    voiceOrbContainer.setAttribute("tabindex", "0");
    voiceOrbContainer.setAttribute("aria-label", "Voice agent: tap to start, interrupt, or speak");
    voiceOrbContainer.addEventListener("click", function () {
      unlockReplyAudio();
      if (speechActive || audioElementPlaying()) {
        stopSpeaking();
        if (liveSessionActive) {
          wbVoiceStatus.textContent = "Interrupted. Listening again… / தொடர்ந்து பேசுங்கள்.";
          setTimeout(function () {
            if (liveSessionActive) {
              startBrowserSpeechTurn();
            }
          }, 180);
        } else {
          setOrbState("idle");
          wbVoiceStatus.textContent = "Stopped. Tap Start Live Voice Conversation to talk.";
        }
        return;
      }
      if (liveSessionActive) {
        startBrowserSpeechTurn();
      } else {
        startLiveSession();
      }
    });
    voiceOrbContainer.addEventListener("keydown", function (event) {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        voiceOrbContainer.click();
      }
    });
  }

  if (wbLangSelect) {
    wbLangSelect.addEventListener("change", function () {
      if (!liveSessionActive) {
        return;
      }
      abortRecognition();
      stopSpeaking();
      setOrbState("idle");
      wbVoiceStatus.textContent = "Language switched. Tap the orb to continue. / தொடர அழுத்துங்கள்.";
    });
  }

  wbStopSpeakBtn.addEventListener("click", function () {
    const wasSpeaking = speechActive || audioElementPlaying();
    abortRecognition();
    stopSpeaking();
    setOrbState("idle");
    if (liveSessionActive) {
      wbVoiceStatus.textContent = wasSpeaking
        ? "Speech stopped. Tap the orb to keep talking. / பேச்சை நிறுத்தியது."
        : "Microphone paused. Tap the orb to resume. / தொடர அழுத்துங்கள்.";
    } else {
      wbVoiceStatus.textContent = "Speech stopped.";
    }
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
    unlockReplyAudio();
    runVoiceAgentTurn(q, null);
  });

  wellbeingChips.forEach(function (chip) {
    chip.addEventListener("click", function () {
      const theme = chip.getAttribute("data-theme"); // normally null now: prompts send the full sentence, so theme is not forced
      const query = (chip.getAttribute("data-query") || chip.getAttribute("data-prompt") || "").trim();
      unlockReplyAudio();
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
      const pos = i * ratio;
      const idx = Math.floor(pos);
      const frac = pos - idx;
      const s0 = floatBuf[Math.min(idx, floatBuf.length - 1)];
      const s1 = floatBuf[Math.min(idx + 1, floatBuf.length - 1)];
      out[i] = s0 + (s1 - s0) * frac;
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
    const langParam = (wbLangSelect && wbLangSelect.value === "en") ? "en" : "ta";
    wbVoiceStatus.textContent = "Transcribing speech via AI4Bharat IndicConformer…";
    try {
      const resp = await fetch("/api/voice/transcribe?language=" + encodeURIComponent(langParam), {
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
      if (st.silentGain) {
        st.silentGain.disconnect();
      }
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
      wbWavRecBtn.textContent = "⏺ Record 16kHz WAV (IndicConformer)";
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
      const silentGain = ctx.createGain();
      silentGain.gain.value = 0;
      const chunks = [];
      processor.onaudioprocess = function (ev) {
        chunks.push(new Float32Array(ev.inputBuffer.getChannelData(0)));
      };
      source.connect(processor);
      processor.connect(silentGain);
      silentGain.connect(ctx.destination);
      wavRecState = { stream: stream, ctx: ctx, source: source, processor: processor, silentGain: silentGain, chunks: chunks, sampleRate: ctx.sampleRate };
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
  loadServerCapabilities();
  loadChapters();
  loadKuralById(1);
  initChatWelcome();
})();
