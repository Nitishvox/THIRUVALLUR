(function () {
  "use strict";

  const DEBOUNCE_MS = 250;

  const navHome = document.getElementById("nav-home");
  const navChapters = document.getElementById("nav-chapters");
  const navChat = document.getElementById("nav-chat");
  const themeBtn = document.getElementById("themeBtn");

  const viewHome = document.getElementById("view-home");
  const viewChapters = document.getElementById("view-chapters");
  const viewChat = document.getElementById("view-chat");

  const searchForm = document.getElementById("search-form");
  const searchInput = document.getElementById("search-input");
  const clearSearchBtn = document.getElementById("clear-search-btn");
  const chapterSelect = document.getElementById("chapter-select");
  const randomBtn = document.getElementById("random-btn");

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
  const promptChips = document.querySelectorAll(".prompt-chip");

  let debounceTimer = null;
  let lastAction = null;
  let chaptersCache = null;
  let chatHistory = [];

  /* Dark / Light Theme Toggle */
  themeBtn.addEventListener("click", function () {
    const root = document.documentElement;
    const nextTheme = root.dataset.theme === "dark" ? "light" : "dark";
    root.dataset.theme = nextTheme;
    themeBtn.textContent = nextTheme === "dark" ? "☀ Light" : "☾ Dark";
  });

  function setActiveView(view) {
    const showHome = view === "home";
    const showChapters = view === "chapters";
    const showChat = view === "chat";

    viewHome.hidden = !showHome;
    viewChapters.hidden = !showChapters;
    viewChat.hidden = !showChat;

    navHome.classList.toggle("is-active", showHome);
    navChapters.classList.toggle("is-active", showChapters);
    navChat.classList.toggle("is-active", showChat);

    navHome.setAttribute("aria-pressed", String(showHome));
    navChapters.setAttribute("aria-pressed", String(showChapters));
    navChat.setAttribute("aria-pressed", String(showChat));

    if (showChat) {
      chatInput.focus();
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

  function speakTamilKural(kural) {
    try {
      if (!("speechSynthesis" in window)) {
        return;
      }
      const u = new SpeechSynthesisUtterance(kural.tamil_line_1 + " " + kural.tamil_line_2);
      u.lang = "ta-IN";
      window.speechSynthesis.cancel();
      window.speechSynthesis.speak(u);
    } catch (_) {
      // Ignore browser TTS availability errors
    }
  }

  function createRope(sideClass) {
    const rope = document.createElement("div");
    rope.className = "rope " + sideClass;
    const knot = document.createElement("div");
    knot.className = "knot";
    const strand = document.createElement("div");
    strand.className = "strand";
    rope.appendChild(knot);
    rope.appendChild(strand);
    return rope;
  }

  function createKuralCard(kural, navOptions) {
    const article = document.createElement("article");
    article.className = "kural-card";

    const topRow = document.createElement("div");
    topRow.className = "top-row";

    const metaLeft = document.createElement("span");
    metaLeft.className = "kural-no";
    metaLeft.textContent = kural.book_ta + " · குறள் " + kural.id + " / 1330";

    const metaRight = document.createElement("span");
    metaRight.textContent = kural.book + " · " + kural.iyal_name;

    topRow.appendChild(metaLeft);
    topRow.appendChild(metaRight);

    const sectionTitle = document.createElement("h3");
    sectionTitle.className = "kural-section-heading";
    sectionTitle.textContent = kural.chapter_number + ". " + kural.chapter_name_ta;

    const stage = document.createElement("div");
    stage.className = "stage";

    if (navOptions && navOptions.showStepNav) {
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

    const plankWrap = document.createElement("div");
    plankWrap.className = "plank-wrap";

    const plank = document.createElement("div");
    plank.className = "plank";
    plank.appendChild(createRope("left"));

    const kuralText = document.createElement("div");
    kuralText.className = "kural-text";
    kuralText.setAttribute("lang", "ta");
    kuralText.appendChild(document.createTextNode(kural.tamil_line_1));
    kuralText.appendChild(document.createElement("br"));
    kuralText.appendChild(document.createTextNode(kural.tamil_line_2));
    plank.appendChild(kuralText);

    plank.appendChild(createRope("right"));
    plankWrap.appendChild(plank);
    stage.appendChild(plankWrap);

    if (navOptions && navOptions.showStepNav) {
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

    article.appendChild(topRow);
    article.appendChild(sectionTitle);
    article.appendChild(stage);
    article.appendChild(meaning);
    article.appendChild(translator);
    article.appendChild(controls);
    return article;
  }

  function renderKurals(kurals, summaryText, cardOptions) {
    clearResults();
    resultsMeta.textContent = summaryText || "";

    if (!kurals || kurals.length === 0) {
      showStatus("No matching kurals found. Try another Tamil or English word.");
      return;
    }

    hideStatus();
    const fragment = document.createDocumentFragment();
    for (const k of kurals) {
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

  navHome.addEventListener("click", function () {
    setActiveView("home");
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

  loadChapters();
  loadKuralById(1);
  initChatWelcome();
})();
