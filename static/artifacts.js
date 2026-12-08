(function (global) {
  "use strict";

  const SVG_NS = "http://www.w3.org/2000/svg";

  const ARTIFACT_STYLES = [
    { id: "plank", label_ta: "ஓலைச்சுவடி", label_en: "Palm-Leaf Plank" },
    { id: "stele", label_ta: "செங்குத்துச் சுவடி", label_en: "Vertical Tablet" },
    { id: "stone", label_ta: "கல்வெட்டு", label_en: "Temple Inscription" },
    { id: "scroll", label_ta: "திருமுகம்", label_en: "Royal Scroll" },
    { id: "kolam", label_ta: "கோலம்", label_en: "Kolam Mandala" },
  ];

  let svgIdSeq = 0;

  function nextUid(prefix) {
    svgIdSeq += 1;
    return prefix + "_" + svgIdSeq;
  }

  function svgEl(tag, attrs, children) {
    const node = document.createElementNS(SVG_NS, tag);
    if (attrs) {
      for (const key of Object.keys(attrs)) {
        node.setAttribute(key, String(attrs[key]));
      }
    }
    if (children) {
      for (const ch of children) {
        if (typeof ch === "string") {
          node.appendChild(document.createTextNode(ch));
        } else if (ch) {
          node.appendChild(ch);
        }
      }
    }
    return node;
  }

  function pickRandomArtifactStyle(excludeId) {
    const pool = excludeId
      ? ARTIFACT_STYLES.filter(function (s) { return s.id !== excludeId; })
      : ARTIFACT_STYLES;
    return pool[Math.floor(Math.random() * pool.length)].id;
  }

  function getStyleMeta(id) {
    return ARTIFACT_STYLES.find(function (s) { return s.id === id; }) || ARTIFACT_STYLES[0];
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

  /* 1. Classic Horizontal Palm-Leaf Plank */
  function buildPlankArtifact(kural) {
    const wrap = document.createElement("div");
    wrap.className = "plank-wrap";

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
    wrap.appendChild(plank);
    return wrap;
  }

  /* 2. Vertical Tablet SVG Artifact (inspired by user's 438x876 umber-shadow parchment SVG) */
  function buildSteleArtifact(kural) {
    const wrap = document.createElement("div");
    wrap.className = "artifact-svg-wrap artifact-stele-wrap";

    const fShadow = nextUid("stele_dd");
    const fBlur = nextUid("stele_blur");
    const gRadial = nextUid("stele_rad");
    const gBody = nextUid("stele_body");
    const fGrain = nextUid("stele_grain");

    const svg = svgEl("svg", {
      viewBox: "0 0 438 560",
      class: "artifact-svg artifact-stele-svg",
      role: "img",
      "aria-label": "Kural " + kural.id + " vertical parchment tablet artifact",
    });

    const defs = svgEl("defs", {}, [
      svgEl("filter", {
        id: fShadow,
        x: "0", y: "0", width: "438", height: "560",
        filterUnits: "userSpaceOnUse",
        "color-interpolation-filters": "sRGB",
      }, [
        svgEl("feFlood", { "flood-opacity": "0", result: "BackgroundImageFix" }),
        svgEl("feColorMatrix", { in: "SourceAlpha", type: "matrix", values: "0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 127 0", result: "hardAlpha" }),
        svgEl("feOffset", { dy: "20" }),
        svgEl("feGaussianBlur", { stdDeviation: "28" }),
        svgEl("feComposite", { in2: "hardAlpha", operator: "out" }),
        svgEl("feColorMatrix", { type: "matrix", values: "0 0 0 0 0.290196 0 0 0 0 0.188235 0 0 0 0 0.0588235 0 0 0 0.3 0" }),
        svgEl("feBlend", { mode: "normal", in2: "BackgroundImageFix", result: "effect1" }),
        svgEl("feColorMatrix", { in: "SourceAlpha", type: "matrix", values: "0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 127 0", result: "hardAlpha2" }),
        svgEl("feOffset", { dy: "6" }),
        svgEl("feGaussianBlur", { stdDeviation: "12" }),
        svgEl("feComposite", { in2: "hardAlpha2", operator: "out" }),
        svgEl("feColorMatrix", { type: "matrix", values: "0 0 0 0 0.290196 0 0 0 0 0.188235 0 0 0 0 0.0588235 0 0 0 0.22 0" }),
        svgEl("feBlend", { mode: "normal", in2: "effect1", result: "effect2" }),
        svgEl("feBlend", { mode: "normal", in: "SourceGraphic", in2: "effect2", result: "shape" }),
      ]),
      svgEl("filter", { id: fBlur, x: "60", y: "446", width: "318", height: "110", filterUnits: "userSpaceOnUse" }, [
        svgEl("feGaussianBlur", { stdDeviation: "16" }),
      ]),
      svgEl("radialGradient", {
        id: gRadial, cx: "0", cy: "0", r: "1", gradientUnits: "userSpaceOnUse",
        gradientTransform: "translate(219 500) scale(140 40)",
      }, [
        svgEl("stop", { "stop-color": "#4A300F", "stop-opacity": "0.28" }),
        svgEl("stop", { offset: "0.75", "stop-color": "#4A300F", "stop-opacity": "0" }),
      ]),
      svgEl("linearGradient", { id: gBody, x1: "88", y1: "42", x2: "350", y2: "496", gradientUnits: "userSpaceOnUse" }, [
        svgEl("stop", { offset: "0", "stop-color": "#f6e7c1" }),
        svgEl("stop", { offset: "0.52", "stop-color": "#e5ca8f" }),
        svgEl("stop", { offset: "1", "stop-color": "#c99b56" }),
      ]),
      svgEl("filter", { id: fGrain, x: "0%", y: "0%", width: "100%", height: "100%" }, [
        svgEl("feTurbulence", { type: "fractalNoise", baseFrequency: "0.04 0.35", numOctaves: "3", result: "noise" }),
        svgEl("feColorMatrix", { type: "matrix", values: "0 0 0 0 0.45  0 0 0 0 0.30  0 0 0 0 0.12  0 0 0 0.08 0" }),
      ]),
    ]);
    svg.appendChild(defs);

    /* Radial ambient floor shadow */
    svg.appendChild(svgEl("g", { filter: "url(#" + fBlur + ")" }, [
      svgEl("rect", { x: "104", y: "476", width: "230", height: "48", fill: "url(#" + gRadial + ")" }),
    ]));

    /* Tablet body with layered warm umber drop shadow */
    const bodyGroup = svgEl("g", { filter: "url(#" + fShadow + ")" }, [
      svgEl("rect", {
        x: "64", y: "36", width: "310", height: "456", rx: "18",
        fill: "url(#" + gBody + ")", stroke: "#8a5c28", "stroke-width": "1.5",
      }),
      svgEl("rect", {
        x: "64", y: "36", width: "310", height: "456", rx: "18",
        fill: "#FBFBFB", style: "mix-blend-mode:multiply", filter: "url(#" + fGrain + ")",
      }),
      svgEl("rect", {
        x: "76", y: "48", width: "286", height: "432", rx: "12",
        fill: "none", stroke: "#7a4b1e", "stroke-width": "1", "stroke-dasharray": "4 3", opacity: "0.65",
      }),
    ]);
    svg.appendChild(bodyGroup);

    /* Decorative Tamil finial & binding cords */
    svg.appendChild(svgEl("circle", { cx: "219", cy: "76", r: "14", fill: "#6b2615", opacity: "0.88" }));
    svg.appendChild(svgEl("circle", { cx: "219", cy: "76", r: "6", fill: "#f6e7c1" }));
    svg.appendChild(svgEl("text", {
      x: "219", y: "114", "text-anchor": "middle",
      fill: "#5c2f17", "font-family": "Noto Serif Tamil, serif", "font-size": "13", "font-weight": "700",
    }, ["திருக்குறள் · #" + kural.id]));
    svg.appendChild(svgEl("line", { x1: "114", y1: "128", x2: "324", y2: "128", stroke: "#8a5c28", "stroke-width": "1", opacity: "0.5" }));

    /* Tamil lines via foreignObject for crisp Tamil shaping/ligatures */
    const fo = svgEl("foreignObject", { x: "84", y: "146", width: "270", height: "240" });
    const inner = document.createElement("div");
    inner.setAttribute("xmlns", "http://www.w3.org/1999/xhtml");
    inner.className = "stele-fo-text";
    inner.setAttribute("lang", "ta");
    const p1 = document.createElement("p");
    p1.textContent = kural.tamil_line_1;
    const p2 = document.createElement("p");
    p2.textContent = kural.tamil_line_2;
    inner.appendChild(p1);
    inner.appendChild(p2);
    fo.appendChild(inner);
    svg.appendChild(fo);

    svg.appendChild(svgEl("line", { x1: "114", y1: "400", x2: "324", y2: "400", stroke: "#8a5c28", "stroke-width": "1", opacity: "0.5" }));
    svg.appendChild(svgEl("text", {
      x: "219", y: "426", "text-anchor": "middle",
      fill: "#5c2f17", "font-family": "Noto Sans Tamil, sans-serif", "font-size": "12", "font-weight": "600",
    }, [kural.chapter_name_ta]));
    svg.appendChild(svgEl("text", {
      x: "219", y: "448", "text-anchor": "middle",
      fill: "#7a4b1e", "font-family": "EB Garamond, Georgia, serif", "font-size": "12", "font-style": "italic",
    }, [kural.book_ta + " · " + kural.book]));

    wrap.appendChild(svg);
    return wrap;
  }

  /* 3. Chola Temple Granite Stone Inscription (கல்வெட்டு) */
  function buildStoneArtifact(kural) {
    const wrap = document.createElement("div");
    wrap.className = "artifact-svg-wrap artifact-stone-wrap";

    const gStone = nextUid("stone_grad");
    const fStone = nextUid("stone_grain");

    const svg = svgEl("svg", {
      viewBox: "0 0 760 270",
      class: "artifact-svg artifact-stone-svg",
      role: "img",
      "aria-label": "Kural " + kural.id + " temple stone inscription",
    });

    svg.appendChild(svgEl("defs", {}, [
      svgEl("linearGradient", { id: gStone, x1: "0", y1: "0", x2: "760", y2: "270", gradientUnits: "userSpaceOnUse" }, [
        svgEl("stop", { offset: "0", "stop-color": "#3d3a35" }),
        svgEl("stop", { offset: "0.5", "stop-color": "#2b2824" }),
        svgEl("stop", { offset: "1", "stop-color": "#1e1c19" }),
      ]),
      svgEl("filter", { id: fStone }, [
        svgEl("feTurbulence", { type: "fractalNoise", baseFrequency: "0.65", numOctaves: "2" }),
        svgEl("feColorMatrix", { type: "matrix", values: "0 0 0 0 1  0 0 0 0 0.96  0 0 0 0 0.85  0 0 0 0.06 0" }),
      ]),
    ]));

    svg.appendChild(svgEl("rect", { x: "8", y: "8", width: "744", height: "254", rx: "10", fill: "url(#" + gStone + ")", stroke: "#8a7350", "stroke-width": "2" }));
    svg.appendChild(svgEl("rect", { x: "8", y: "8", width: "744", height: "254", rx: "10", fill: "#fff", filter: "url(#" + fStone + ")" }));
    svg.appendChild(svgEl("rect", { x: "20", y: "20", width: "720", height: "230", rx: "6", fill: "none", stroke: "#c8a96e", "stroke-width": "1.2", opacity: "0.65" }));

    /* Four corner lotus studs */
    const corners = [[34, 34], [726, 34], [34, 236], [726, 236]];
    for (const pt of corners) {
      svg.appendChild(svgEl("circle", { cx: pt[0], cy: pt[1], r: "6", fill: "#c8a96e", opacity: "0.8" }));
    }

    svg.appendChild(svgEl("text", {
      x: "380", y: "50", "text-anchor": "middle",
      fill: "#d9ba7b", "font-family": "Noto Sans Tamil, sans-serif", "font-size": "13", "letter-spacing": "2",
    }, ["கல்வெட்டு · INSCRIPTION #" + kural.id]));

    const fo = svgEl("foreignObject", { x: "48", y: "66", width: "664", height: "152" });
    const inner = document.createElement("div");
    inner.setAttribute("xmlns", "http://www.w3.org/1999/xhtml");
    inner.className = "stone-fo-text";
    inner.setAttribute("lang", "ta");
    inner.appendChild(document.createTextNode(kural.tamil_line_1));
    inner.appendChild(document.createElement("br"));
    inner.appendChild(document.createTextNode(kural.tamil_line_2));
    fo.appendChild(inner);
    svg.appendChild(fo);

    wrap.appendChild(svg);
    return wrap;
  }

  /* 4. Royal Silk & Parchment Scroll (திருமுகம்) */
  function buildScrollArtifact(kural) {
    const wrap = document.createElement("div");
    wrap.className = "artifact-svg-wrap artifact-scroll-wrap";

    const gPaper = nextUid("scroll_paper");
    const gRoller = nextUid("scroll_roller");

    const svg = svgEl("svg", {
      viewBox: "0 0 760 280",
      class: "artifact-svg artifact-scroll-svg",
      role: "img",
      "aria-label": "Kural " + kural.id + " royal parchment scroll",
    });

    svg.appendChild(svgEl("defs", {}, [
      svgEl("linearGradient", { id: gPaper, x1: "0", y1: "0", x2: "0", y2: "280", gradientUnits: "userSpaceOnUse" }, [
        svgEl("stop", { offset: "0", "stop-color": "#d8b47c" }),
        svgEl("stop", { offset: "0.14", "stop-color": "#fbf0d2" }),
        svgEl("stop", { offset: "0.86", "stop-color": "#f3dfae" }),
        svgEl("stop", { offset: "1", "stop-color": "#c99c5b" }),
      ]),
      svgEl("linearGradient", { id: gRoller, x1: "0", y1: "0", x2: "0", y2: "280", gradientUnits: "userSpaceOnUse" }, [
        svgEl("stop", { offset: "0", "stop-color": "#5c2f17" }),
        svgEl("stop", { offset: "0.45", "stop-color": "#a86632" }),
        svgEl("stop", { offset: "1", "stop-color": "#45200d" }),
      ]),
    ]));

    /* Scroll parchment sheet */
    svg.appendChild(svgEl("rect", { x: "44", y: "24", width: "672", height: "232", rx: "6", fill: "url(#" + gPaper + ")", stroke: "#9e733b", "stroke-width": "1.5" }));
    /* Left & right wooden scroll rods */
    svg.appendChild(svgEl("rect", { x: "20", y: "10", width: "28", height: "260", rx: "12", fill: "url(#" + gRoller + ")" }));
    svg.appendChild(svgEl("rect", { x: "712", y: "10", width: "28", height: "260", rx: "12", fill: "url(#" + gRoller + ")" }));
    /* Inner border */
    svg.appendChild(svgEl("rect", { x: "66", y: "40", width: "628", height: "200", rx: "4", fill: "none", stroke: "#8a4a2a", "stroke-width": "1", opacity: "0.45" }));

    /* Wax seal badge */
    svg.appendChild(svgEl("circle", { cx: "654", cy: "206", r: "20", fill: "#8c2416", opacity: "0.9" }));
    svg.appendChild(svgEl("circle", { cx: "654", cy: "206", r: "14", fill: "none", stroke: "#f6d79b", "stroke-width": "1" }));
    svg.appendChild(svgEl("text", {
      x: "654", y: "210", "text-anchor": "middle",
      fill: "#f9e8c3", "font-family": "Noto Sans Tamil, sans-serif", "font-size": "10", "font-weight": "700",
    }, [String(kural.id)]));

    const fo = svgEl("foreignObject", { x: "80", y: "62", width: "570", height: "160" });
    const inner = document.createElement("div");
    inner.setAttribute("xmlns", "http://www.w3.org/1999/xhtml");
    inner.className = "scroll-fo-text";
    inner.setAttribute("lang", "ta");
    inner.appendChild(document.createTextNode(kural.tamil_line_1));
    inner.appendChild(document.createElement("br"));
    inner.appendChild(document.createTextNode(kural.tamil_line_2));
    fo.appendChild(inner);
    svg.appendChild(fo);

    wrap.appendChild(svg);
    return wrap;
  }

  /* 5. Sacred Kolam Medallion Artifact (கோலம் — Mindful Well-being Frame) */
  function buildKolamArtifact(kural) {
    const wrap = document.createElement("div");
    wrap.className = "artifact-svg-wrap artifact-kolam-wrap";

    const gGlow = nextUid("kolam_glow");
    const svg = svgEl("svg", {
      viewBox: "0 0 720 300",
      class: "artifact-svg artifact-kolam-svg",
      role: "img",
      "aria-label": "Kural " + kural.id + " kolam mandala artifact",
    });

    svg.appendChild(svgEl("defs", {}, [
      svgEl("radialGradient", { id: gGlow, cx: "50%", cy: "50%", r: "55%" }, [
        svgEl("stop", { offset: "0", "stop-color": "#fffaf0" }),
        svgEl("stop", { offset: "0.72", "stop-color": "#f3e3bd" }),
        svgEl("stop", { offset: "1", "stop-color": "#dcc088" }),
      ]),
    ]));

    svg.appendChild(svgEl("rect", { x: "14", y: "14", width: "692", height: "272", rx: "28", fill: "url(#" + gGlow + ")", stroke: "#8a5c28", "stroke-width": "2" }));

    /* Pulli Kolam dot pattern along left and right wings */
    const cols = [46, 68, 90, 630, 652, 674];
    const rows = [70, 110, 150, 190, 230];
    for (const cx of cols) {
      for (const cy of rows) {
        svg.appendChild(svgEl("circle", { cx: cx, cy: cy, r: "2.5", fill: "#6b2615", opacity: "0.5" }));
      }
    }
    svg.appendChild(svgEl("ellipse", { cx: "360", cy: "150", rx: "230", ry: "112", fill: "none", stroke: "#6b2615", "stroke-width": "1.2", "stroke-dasharray": "6 4", opacity: "0.55" }));
    svg.appendChild(svgEl("ellipse", { cx: "360", cy: "150", rx: "218", ry: "100", fill: "none", stroke: "#8a5c28", "stroke-width": "1", opacity: "0.55" }));

    svg.appendChild(svgEl("text", {
      x: "360", y: "42", "text-anchor": "middle",
      fill: "#6b2615", "font-family": "Noto Sans Tamil, sans-serif", "font-size": "12", "font-weight": "700",
    }, ["✦ கோலம் · நலவாழ்வு தியானம் ✦"]));

    const fo = svgEl("foreignObject", { x: "115", y: "66", width: "490", height: "170" });
    const inner = document.createElement("div");
    inner.setAttribute("xmlns", "http://www.w3.org/1999/xhtml");
    inner.className = "kolam-fo-text";
    inner.setAttribute("lang", "ta");
    inner.appendChild(document.createTextNode(kural.tamil_line_1));
    inner.appendChild(document.createElement("br"));
    inner.appendChild(document.createTextNode(kural.tamil_line_2));
    fo.appendChild(inner);
    svg.appendChild(fo);

    wrap.appendChild(svg);
    return wrap;
  }

  function renderKuralArtifact(kural, styleId) {
    const resolved = styleId === "random" ? pickRandomArtifactStyle() : (styleId || "plank");
    if (resolved === "stele") {
      return buildSteleArtifact(kural);
    }
    if (resolved === "stone") {
      return buildStoneArtifact(kural);
    }
    if (resolved === "scroll") {
      return buildScrollArtifact(kural);
    }
    if (resolved === "kolam") {
      return buildKolamArtifact(kural);
    }
    return buildPlankArtifact(kural);
  }

  global.KuralArtifacts = {
    STYLES: ARTIFACT_STYLES,
    pickRandomArtifactStyle: pickRandomArtifactStyle,
    getStyleMeta: getStyleMeta,
    renderKuralArtifact: renderKuralArtifact,
  };
})(window);
