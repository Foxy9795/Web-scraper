components/pricehound/ArbitrageStream.jsx"
/*!*******************************************************!*\
  !*** ./src/components/pricehound/ArbitrageStream.jsx ***!
  \*******************************************************/
(module, __webpack_exports__, __webpack_require__) {

"use strict";
__webpack_require__.r(__webpack_exports__);
/* harmony export */ __webpack_require__.d(__webpack_exports__, {
/* harmony export */   ArbitrageStream: () => (/* binding */ ArbitrageStream)
/* harmony export */ });
/* harmony import */ var framer_motion__WEBPACK_IMPORTED_MODULE_0__ = __webpack_require__(/*! framer-motion */ "./node_modules/framer-motion/dist/es/components/AnimatePresence/index.mjs");
/* harmony import */ var framer_motion__WEBPACK_IMPORTED_MODULE_1__ = __webpack_require__(/*! framer-motion */ "./node_modules/framer-motion/dist/es/render/components/motion/proxy.mjs");
/* harmony import */ var lucide_react__WEBPACK_IMPORTED_MODULE_2__ = __webpack_require__(/*! lucide-react */ "./node_modules/lucide-react/dist/esm/icons/check.js");
/* harmony import */ var lucide_react__WEBPACK_IMPORTED_MODULE_3__ = __webpack_require__(/*! lucide-react */ "./node_modules/lucide-react/dist/esm/icons/plus.js");
/* harmony import */ var lucide_react__WEBPACK_IMPORTED_MODULE_4__ = __webpack_require__(/*! lucide-react */ "./node_modules/lucide-react/dist/esm/icons/shield-check.js");
/* harmony import */ var react__WEBPACK_IMPORTED_MODULE_5__ = __webpack_require__(/*! react */ "./node_modules/react/index.js");
/* harmony import */ var react__WEBPACK_IMPORTED_MODULE_5___default = /*#__PURE__*/__webpack_require__.n(react__WEBPACK_IMPORTED_MODULE_5__);
/* harmony import */ var _data__WEBPACK_IMPORTED_MODULE_6__ = __webpack_require__(/*! ./data */ "./src/components/pricehound/data.js");
/* harmony import */ var _atoms__WEBPACK_IMPORTED_MODULE_7__ = __webpack_require__(/*! ./atoms */ "./src/components/pricehound/atoms.jsx");
/* harmony import */ var _PriceHoundContext__WEBPACK_IMPORTED_MODULE_8__ = __webpack_require__(/*! ./PriceHoundContext */ "./src/components/pricehound/PriceHoundContext.jsx");
/* harmony import */ var react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__ = __webpack_require__(/*! react/jsx-dev-runtime */ "./node_modules/react/jsx-dev-runtime.js");
/* provided dependency */ var __react_refresh_utils__ = __webpack_require__(/*! ./node_modules/@pmmmwh/react-refresh-webpack-plugin/lib/runtime/RefreshUtils.js */ "./node_modules/@pmmmwh/react-refresh-webpack-plugin/lib/runtime/RefreshUtils.js");
__webpack_require__.$Refresh$.runtime = __webpack_require__(/*! ./node_modules/react-refresh/runtime.js */ "./node_modules/react-refresh/runtime.js");

var _jsxFileName = "/app/frontend/src/components/pricehound/ArbitrageStream.jsx",
  _s = __webpack_require__.$Refresh$.signature(),
  _s2 = __webpack_require__.$Refresh$.signature();







let uid = 0;
const make = (i, secsAgo = 0) => {
  const t = _data__WEBPACK_IMPORTED_MODULE_6__.STREAM_POOL[i % _data__WEBPACK_IMPORTED_MODULE_6__.STREAM_POOL.length];
  return {
    ...t,
    key: `s${uid++}`,
    id: `stream-${t.name}`,
    at: Date.now() - secsAgo * 1000
  };
};
const ago = (at, now) => {
  const s = Math.max(1, Math.floor((now - at) / 1000));
  return s < 60 ? `${s}s ago` : `${Math.floor(s / 60)}m ago`;
};
const StreamRow = ({
  item,
  now,
  fresh
}) => {
  _s();
  const {
    track,
    isTracked
  } = (0,_PriceHoundContext__WEBPACK_IMPORTED_MODULE_8__.usePH)();
  const on = isTracked(item.id);
  const pct = Math.round((1 - item.to / item.from) * 100);
  return /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)(framer_motion__WEBPACK_IMPORTED_MODULE_1__.motion.li, {
    layout: true,
    initial: {
      opacity: 0,
      y: -24,
      scale: 0.97
    },
    animate: {
      opacity: 1,
      y: 0,
      scale: 1
    },
    exit: {
      opacity: 0,
      x: 40
    },
    transition: {
      type: "spring",
      stiffness: 300,
      damping: 30
    },
    className: `group relative flex items-center gap-3 rounded-2xl border p-2.5 pr-3 transition-colors duration-700 ${fresh ? "border-emerald-400/40 bg-emerald-400/[0.07]" : "border-white/[0.06] bg-white/[0.02] hover:border-white/15"}`,
    "data-testid": "arbitrage-stream-item",
    "x-file-name": "ArbitrageStream",
    "x-line-number": "24",
    "x-column": "4",
    "x-component": "li",
    "x-id": "ArbitrageStream_24_4",
    "x-dynamic": "false",
    children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)("div", {
      className: "h-14 w-14 shrink-0 overflow-hidden rounded-xl bg-white p-1",
      "x-file-name": "ArbitrageStream",
      "x-line-number": "33",
      "x-column": "6",
      "x-component": "div",
      "x-id": "ArbitrageStream_33_6",
      "x-dynamic": "false",
      children: /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)("img", {
        src: item.image,
        alt: item.name,
        className: "h-full w-full object-contain mix-blend-multiply",
        "x-file-name": "ArbitrageStream",
        "x-line-number": "34",
        "x-column": "8",
        "x-component": "img",
        "x-id": "ArbitrageStream_34_8",
        "x-dynamic": "false"
      }, void 0, false, {
        fileName: _jsxFileName,
        lineNumber: 34,
        columnNumber: 9
      }, undefined)
    }, void 0, false, {
      fileName: _jsxFileName,
      lineNumber: 33,
      columnNumber: 7
    }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)("div", {
      className: "min-w-0 flex-1",
      "x-file-name": "ArbitrageStream",
      "x-line-number": "36",
      "x-column": "6",
      "x-component": "div",
      "x-id": "ArbitrageStream_36_6",
      "x-dynamic": "false",
      children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)("div", {
        className: "flex items-center gap-1.5 text-[11px] text-slate-400",
        "x-file-name": "ArbitrageStream",
        "x-line-number": "37",
        "x-column": "8",
        "x-component": "div",
        "x-id": "ArbitrageStream_37_8",
        "x-dynamic": "false",
        children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)(_atoms__WEBPACK_IMPORTED_MODULE_7__.StoreMark, {
          id: item.store,
          size: 15,
          "x-file-name": "ArbitrageStream",
          "x-line-number": "38",
          "x-column": "10",
          "x-component": "StoreMark",
          "x-id": "ArbitrageStream_38_10",
          "x-dynamic": "true"
        }, void 0, false, {
          fileName: _jsxFileName,
          lineNumber: 38,
          columnNumber: 11
        }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)("span", {
          "x-file-name": "ArbitrageStream",
          "x-line-number": "39",
          "x-column": "10",
          "x-component": "span",
          "x-id": "ArbitrageStream_39_10",
          "x-dynamic": "true",
          "x-source-type": "static-imported",
          "x-source-var": "STORES",
          "x-source-file": "./data",
          "x-source-file-abs": "/app/frontend/src/components/pricehound/data.js",
          "x-source-line": "18",
          "x-source-path": "name",
          "x-source-editable": "true",
          children: _data__WEBPACK_IMPORTED_MODULE_6__.STORES[item.store].name
        }, void 0, false, {
          fileName: _jsxFileName,
          lineNumber: 39,
          columnNumber: 11
        }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)("span", {
          className: "text-slate-600",
          "x-file-name": "ArbitrageStream",
          "x-line-number": "40",
          "x-column": "10",
          "x-component": "span",
          "x-id": "ArbitrageStream_40_10",
          "x-dynamic": "false",
          children: "\xB7"
        }, void 0, false, {
          fileName: _jsxFileName,
          lineNumber: 40,
          columnNumber: 11
        }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)("span", {
          "x-file-name": "ArbitrageStream",
          "x-line-number": "41",
          "x-column": "10",
          "x-component": "span",
          "x-id": "ArbitrageStream_41_10",
          "x-dynamic": "true",
          "x-source-type": "computed",
          "x-source-editable": "false",
          children: ago(item.at, now)
        }, void 0, false, {
          fileName: _jsxFileName,
          lineNumber: 41,
          columnNumber: 11
        }, undefined)]
      }, void 0, true, {
        fileName: _jsxFileName,
        lineNumber: 37,
        columnNumber: 9
      }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)("p", {
        className: "mt-0.5 truncate text-sm font-semibold text-white",
        "x-file-name": "ArbitrageStream",
        "x-line-number": "43",
        "x-column": "8",
        "x-component": "p",
        "x-id": "ArbitrageStream_43_8",
        "x-dynamic": "true",
        "x-source-type": "prop",
        "x-source-var": "item",
        "x-source-path": "name",
        "x-source-editable": "false",
        children: item.name
      }, void 0, false, {
        fileName: _jsxFileName,
        lineNumber: 43,
        columnNumber: 9
      }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)("div", {
        className: "mt-0.5 flex items-center gap-2 text-xs",
        "x-file-name": "ArbitrageStream",
        "x-line-number": "44",
        "x-column": "8",
        "x-component": "div",
        "x-id": "ArbitrageStream_44_8",
        "x-dynamic": "false",
        children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)(_atoms__WEBPACK_IMPORTED_MODULE_7__.Price, {
          usd: item.from,
          className: "text-slate-500 line-through",
          "x-file-name": "ArbitrageStream",
          "x-line-number": "45",
          "x-column": "10",
          "x-component": "Price",
          "x-id": "ArbitrageStream_45_10",
          "x-dynamic": "true"
        }, void 0, false, {
          fileName: _jsxFileName,
          lineNumber: 45,
          columnNumber: 11
        }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)(_atoms__WEBPACK_IMPORTED_MODULE_7__.Price, {
          usd: item.to,
          className: "font-bold text-emerald-300",
          "x-file-name": "ArbitrageStream",
          "x-line-number": "46",
          "x-column": "10",
          "x-component": "Price",
          "x-id": "ArbitrageStream_46_10",
          "x-dynamic": "true"
        }, void 0, false, {
          fileName: _jsxFileName,
          lineNumber: 46,
          columnNumber: 11
        }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)("span", {
          className: "rounded-full bg-emerald-400/15 px-1.5 py-0.5 text-[10px] font-bold text-emerald-300",
          "x-file-name": "ArbitrageStream",
          "x-line-number": "47",
          "x-column": "10",
          "x-component": "span",
          "x-id": "ArbitrageStream_47_10",
          "x-dynamic": "true",
          "x-source-type": "unknown",
          "x-source-var": "pct",
          "x-source-editable": "false",
          children: ["\u2212", /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)("span", {
            "data-ve-dynamic": "true",
            "x-excluded": "true",
            style: {
              display: "contents"
            },
            "x-file-name": "ArbitrageStream",
            "x-line-number": "47",
            "x-column": "10",
            "x-component": "span",
            "x-id": "ArbitrageStream_47_10_expr1",
            "x-dynamic": "true",
            "x-source-type": "unknown",
            "x-source-var": "pct",
            "x-source-editable": "false",
            children: pct
          }, void 0, false), "%"]
        }, void 0, true, {
          fileName: _jsxFileName,
          lineNumber: 47,
          columnNumber: 11
        }, undefined)]
      }, void 0, true, {
        fileName: _jsxFileName,
        lineNumber: 44,
        columnNumber: 9
      }, undefined)]
    }, void 0, true, {
      fileName: _jsxFileName,
      lineNumber: 36,
      columnNumber: 7
    }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)(framer_motion__WEBPACK_IMPORTED_MODULE_1__.motion.button, {
      whileTap: {
        scale: 0.85
      },
      onClick: () => track({
        id: item.id,
        name: item.name,
        price: item.to,
        image: item.image,
        store: _data__WEBPACK_IMPORTED_MODULE_6__.STORES[item.store].name
      }),
      className: `flex h-9 w-9 shrink-0 items-center justify-center rounded-full transition-colors duration-300 ${on ? "bg-emerald-400 text-[#04140D]" : "bg-white/[0.07] text-white hover:bg-white hover:text-[#0A0B0E]"}`,
      "aria-label": "Track",
      "data-testid": "arbitrage-stream-track-btn",
      "x-file-name": "ArbitrageStream",
      "x-line-number": "50",
      "x-column": "6",
      "x-component": "button",
      "x-id": "ArbitrageStream_50_6",
      "x-dynamic": "true",
      "x-source-type": "computed",
      "x-source-editable": "false",
      children: on ? /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)(lucide_react__WEBPACK_IMPORTED_MODULE_2__["default"], {
        className: "h-4 w-4",
        strokeWidth: 3
      }, void 0, false, {
        fileName: _jsxFileName,
        lineNumber: 57,
        columnNumber: 15
      }, undefined) : /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)(lucide_react__WEBPACK_IMPORTED_MODULE_3__["default"], {
        className: "h-4 w-4",
        strokeWidth: 2.5
      }, void 0, false, {
        fileName: _jsxFileName,
        lineNumber: 57,
        columnNumber: 63
      }, undefined)
    }, void 0, false, {
      fileName: _jsxFileName,
      lineNumber: 50,
      columnNumber: 7
    }, undefined)]
  }, void 0, true, {
    fileName: _jsxFileName,
    lineNumber: 24,
    columnNumber: 5
  }, undefined);
};
_s(StreamRow, "AzlTjAbDn2c5VYFBojwwurvlk6E=", false, function () {
  return [_PriceHoundContext__WEBPACK_IMPORTED_MODULE_8__.usePH];
});
_c = StreamRow;
const ArbitrageStream = () => {
  _s2();
  const {
    settings
  } = (0,_PriceHoundContext__WEBPACK_IMPORTED_MODULE_8__.usePH)();
  const [items, setItems] = (0,react__WEBPACK_IMPORTED_MODULE_5__.useState)(() => [0, 1, 2, 3, 4, 5].map(i => make(i, 8 + i * 37)));
  const [now, setNow] = (0,react__WEBPACK_IMPORTED_MODULE_5__.useState)(Date.now());
  const [count, setCount] = (0,react__WEBPACK_IMPORTED_MODULE_5__.useState)(2481);
  const next = (0,react__WEBPACK_IMPORTED_MODULE_5__.useRef)(6);
  (0,react__WEBPACK_IMPORTED_MODULE_5__.useEffect)(() => {
    const base = ((settings === null || settings === void 0 ? void 0 : settings.streamSpeed) || 5) * 1000;
    let timer;
    const tick = () => {
      timer = setTimeout(() => {
        setItems(prev => [make(next.current++), ...prev].slice(0, 6));
        setCount(c => c + 1);
        tick();
      }, base * (0.8 + Math.random() * 0.5));
    };
    tick();
    const clock = setInterval(() => setNow(Date.now()), 1000);
    return () => {
      clearTimeout(timer);
      clearInterval(clock);
    };
  }, [settings === null || settings === void 0 ? void 0 : settings.streamSpeed]);
  return /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)("aside", {
    className: "relative flex h-full flex-col overflow-hidden rounded-[28px] border border-white/10 bg-[#111217]/80 p-5 backdrop-blur-md sm:p-6",
    "data-testid": "arbitrage-stream-card",
    "x-file-name": "ArbitrageStream",
    "x-line-number": "86",
    "x-column": "4",
    "x-component": "aside",
    "x-id": "ArbitrageStream_86_4",
    "x-dynamic": "false",
    children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)("div", {
      className: "flex items-start justify-between gap-3",
      "x-file-name": "ArbitrageStream",
      "x-line-number": "87",
      "x-column": "6",
      "x-component": "div",
      "x-id": "ArbitrageStream_87_6",
      "x-dynamic": "false",
      children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)("div", {
        "x-file-name": "ArbitrageStream",
        "x-line-number": "88",
        "x-column": "8",
        "x-component": "div",
        "x-id": "ArbitrageStream_88_8",
        "x-dynamic": "false",
        children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)("div", {
          className: "flex items-center gap-2",
          "x-file-name": "ArbitrageStream",
          "x-line-number": "89",
          "x-column": "10",
          "x-component": "div",
          "x-id": "ArbitrageStream_89_10",
          "x-dynamic": "false",
          children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)("span", {
            className: "relative flex h-2.5 w-2.5",
            "x-file-name": "ArbitrageStream",
            "x-line-number": "90",
            "x-column": "12",
            "x-component": "span",
            "x-id": "ArbitrageStream_90_12",
            "x-dynamic": "false",
            children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)("span", {
              className: "absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-60",
              "x-file-name": "ArbitrageStream",
              "x-line-number": "90",
              "x-column": "56",
              "x-component": "span",
              "x-id": "ArbitrageStream_90_56",
              "x-dynamic": "false"
            }, void 0, false, {
              fileName: _jsxFileName,
              lineNumber: 90,
              columnNumber: 57
            }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)("span", {
              className: "relative inline-flex h-2.5 w-2.5 rounded-full bg-emerald-400",
              "x-file-name": "ArbitrageStream",
              "x-line-number": "90",
              "x-column": "163",
              "x-component": "span",
              "x-id": "ArbitrageStream_90_163",
              "x-dynamic": "false"
            }, void 0, false, {
              fileName: _jsxFileName,
              lineNumber: 90,
              columnNumber: 164
            }, undefined)]
          }, void 0, true, {
            fileName: _jsxFileName,
            lineNumber: 90,
            columnNumber: 13
          }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)("h3", {
            className: "font-display text-xl font-bold tracking-tight text-white",
            "x-file-name": "ArbitrageStream",
            "x-line-number": "91",
            "x-column": "12",
            "x-component": "h3",
            "x-id": "ArbitrageStream_91_12",
            "x-dynamic": "false",
            children: "Live Arbitrage Stream"
          }, void 0, false, {
            fileName: _jsxFileName,
            lineNumber: 91,
            columnNumber: 13
          }, undefined)]
        }, void 0, true, {
          fileName: _jsxFileName,
          lineNumber: 89,
          columnNumber: 11
        }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)("p", {
          className: "mt-1 text-xs text-slate-400",
          "x-file-name": "ArbitrageStream",
          "x-line-number": "93",
          "x-column": "10",
          "x-component": "p",
          "x-id": "ArbitrageStream_93_10",
          "x-dynamic": "false",
          children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)("span", {
            className: "font-semibold text-white tabular-nums",
            "data-testid": "stream-drop-count",
            "x-file-name": "ArbitrageStream",
            "x-line-number": "93",
            "x-column": "53",
            "x-component": "span",
            "x-id": "ArbitrageStream_93_53",
            "x-dynamic": "true",
            "x-source-type": "computed",
            "x-source-editable": "false",
            children: count.toLocaleString()
          }, void 0, false, {
            fileName: _jsxFileName,
            lineNumber: 93,
            columnNumber: 54
          }, undefined), " drops caught today"]
        }, void 0, true, {
          fileName: _jsxFileName,
          lineNumber: 93,
          columnNumber: 11
        }, undefined)]
      }, void 0, true, {
        fileName: _jsxFileName,
        lineNumber: 88,
        columnNumber: 9
      }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)("span", {
        className: "flex shrink-0 items-center gap-1.5 rounded-full border border-emerald-400/30 bg-emerald-400/10 px-2.5 py-1 text-[10px] font-semibold uppercase tracking-[0.12em] text-emerald-300",
        "data-testid": "stream-verified-badge",
        "x-file-name": "ArbitrageStream",
        "x-line-number": "95",
        "x-column": "8",
        "x-component": "span",
        "x-id": "ArbitrageStream_95_8",
        "x-dynamic": "false",
        children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)(lucide_react__WEBPACK_IMPORTED_MODULE_4__["default"], {
          className: "h-3.5 w-3.5",
          "x-file-name": "ArbitrageStream",
          "x-line-number": "96",
          "x-column": "10",
          "x-component": "ShieldCheck",
          "x-id": "ArbitrageStream_96_10",
          "x-dynamic": "false"
        }, void 0, false, {
          fileName: _jsxFileName,
          lineNumber: 96,
          columnNumber: 11
        }, undefined), " Extractive AI Verified"]
      }, void 0, true, {
        fileName: _jsxFileName,
        lineNumber: 95,
        columnNumber: 9
      }, undefined)]
    }, void 0, true, {
      fileName: _jsxFileName,
      lineNumber: 87,
      columnNumber: 7
    }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)("ul", {
      className: "relative mt-5 flex flex-1 flex-col gap-2.5 overflow-hidden",
      "x-file-name": "ArbitrageStream",
      "x-line-number": "99",
      "x-column": "6",
      "x-component": "ul",
      "x-id": "ArbitrageStream_99_6",
      "x-dynamic": "false",
      children: /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)(framer_motion__WEBPACK_IMPORTED_MODULE_0__.AnimatePresence, {
        initial: false,
        mode: "popLayout",
        "x-file-name": "ArbitrageStream",
        "x-line-number": "100",
        "x-column": "8",
        "x-component": "AnimatePresence",
        "x-id": "ArbitrageStream_100_8",
        "x-dynamic": "true",
        "x-source-type": "computed",
        "x-source-editable": "false",
        children: items.map((it, i) => /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)(StreamRow, {
          item: it,
          now: now,
          fresh: i === 0 && now - it.at < 2500,
          "x-file-name": "ArbitrageStream",
          "x-line-number": "101",
          "x-column": "32",
          "x-component": "StreamRow",
          "x-id": "ArbitrageStream_101_32",
          "x-dynamic": "true",
          "x-source-type": "external",
          "x-source-var": "items",
          "x-source-editable": "false",
          "x-array-var": "items",
          "x-array-item-param": "it"
        }, it.key, false, {
          fileName: _jsxFileName,
          lineNumber: 101,
          columnNumber: 33
        }, undefined))
      }, void 0, false, {
        fileName: _jsxFileName,
        lineNumber: 100,
        columnNumber: 9
      }, undefined)
    }, void 0, false, {
      fileName: _jsxFileName,
      lineNumber: 99,
      columnNumber: 7
    }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)("div", {
      className: "pointer-events-none absolute inset-x-0 bottom-0 h-24 bg-gradient-to-t from-[#111217] to-transparent",
      "x-file-name": "ArbitrageStream",
      "x-line-number": "104",
      "x-column": "6",
      "x-component": "div",
      "x-id": "ArbitrageStream_104_6",
      "x-dynamic": "false"
    }, void 0, false, {
      fileName: _jsxFileName,
      lineNumber: 104,
      columnNumber: 7
    }, undefined)]
  }, void 0, true, {
    fileName: _jsxFileName,
    lineNumber: 86,
    columnNumber: 5
  }, undefined);
};
_s2(ArbitrageStream, "uudpGYTLN1gA+oD0Jn88hxBy3t8=", false, function () {
  return [_PriceHoundContext__WEBPACK_IMPORTED_MODULE_8__.usePH];
});
_c2 = ArbitrageStream;
var _c, _c2;
__webpack_require__.$Refresh$.register(_c, "StreamRow");
__webpack_require__.$Refresh$.register(_c2, "ArbitrageStream");

const $ReactRefreshModuleId$ = __webpack_require__.$Refresh$.moduleId;
const $ReactRefreshCurrentExports$ = __react_refresh_utils__.getModuleExports(
	$ReactRefreshModuleId$
);

function $ReactRefreshModuleRuntime$(exports) {
	if (true) {
		let errorOverlay;
		if (true) {
			errorOverlay = false;
		}
		let testMode;
		if (typeof __react_refresh_test__ !== 'undefined') {
			testMode = __react_refresh_test__;
		}
		return __react_refresh_utils__.executeRuntime(
			exports,
			$ReactRefreshModuleId$,
			module.hot,
			errorOverlay,
			testMode
		);
	}
}

if (typeof Promise !== 'undefined' && $ReactRefreshCurrentExports$ instanceof Promise) {
	$ReactRefreshCurrentExports$.then($ReactRefreshModuleRuntime$);
} else {
	$ReactRefreshModuleRuntime$($ReactRefreshCurrentExports$);
}
