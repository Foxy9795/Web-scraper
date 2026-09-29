components/pricehound/SearchDiscovery.jsx"
/*!*******************************************************!*\
  !*** ./src/components/pricehound/SearchDiscovery.jsx ***!
  \*******************************************************/
(module, __webpack_exports__, __webpack_require__) {

"use strict";
__webpack_require__.r(__webpack_exports__);
/* harmony export */ __webpack_require__.d(__webpack_exports__, {
/* harmony export */   SearchDiscovery: () => (/* binding */ SearchDiscovery)
/* harmony export */ });
/* harmony import */ var framer_motion__WEBPACK_IMPORTED_MODULE_0__ = __webpack_require__(/*! framer-motion */ "./node_modules/framer-motion/dist/es/render/components/motion/proxy.mjs");
/* harmony import */ var lucide_react__WEBPACK_IMPORTED_MODULE_1__ = __webpack_require__(/*! lucide-react */ "./node_modules/lucide-react/dist/esm/icons/search.js");
/* harmony import */ var lucide_react__WEBPACK_IMPORTED_MODULE_2__ = __webpack_require__(/*! lucide-react */ "./node_modules/lucide-react/dist/esm/icons/x.js");
/* harmony import */ var _data__WEBPACK_IMPORTED_MODULE_3__ = __webpack_require__(/*! ./data */ "./src/components/pricehound/data.js");
/* harmony import */ var _atoms__WEBPACK_IMPORTED_MODULE_4__ = __webpack_require__(/*! ./atoms */ "./src/components/pricehound/atoms.jsx");
/* harmony import */ var react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_5__ = __webpack_require__(/*! react/jsx-dev-runtime */ "./node_modules/react/jsx-dev-runtime.js");
/* provided dependency */ var __react_refresh_utils__ = __webpack_require__(/*! ./node_modules/@pmmmwh/react-refresh-webpack-plugin/lib/runtime/RefreshUtils.js */ "./node_modules/@pmmmwh/react-refresh-webpack-plugin/lib/runtime/RefreshUtils.js");
__webpack_require__.$Refresh$.runtime = __webpack_require__(/*! ./node_modules/react-refresh/runtime.js */ "./node_modules/react-refresh/runtime.js");

var _jsxFileName = "/app/frontend/src/components/pricehound/SearchDiscovery.jsx";





const SearchDiscovery = ({
  query,
  setQuery,
  filter,
  setFilter,
  count
}) => /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_5__.jsxDEV)("section", {
  className: "relative mx-auto max-w-[1400px] px-5 pt-28 sm:px-8 sm:pt-36",
  "data-testid": "search-section",
  "x-file-name": "SearchDiscovery",
  "x-line-number": "7",
  "x-column": "2",
  "x-component": "section",
  "x-id": "SearchDiscovery_7_2",
  "x-dynamic": "false",
  children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_5__.jsxDEV)(_atoms__WEBPACK_IMPORTED_MODULE_4__.Reveal, {
    className: "text-center",
    "x-file-name": "SearchDiscovery",
    "x-line-number": "8",
    "x-column": "4",
    "x-component": "Reveal",
    "x-id": "SearchDiscovery_8_4",
    "x-dynamic": "true",
    children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_5__.jsxDEV)("span", {
      className: "text-[11px] font-semibold uppercase tracking-[0.24em] text-emerald-300",
      "x-file-name": "SearchDiscovery",
      "x-line-number": "9",
      "x-column": "6",
      "x-component": "span",
      "x-id": "SearchDiscovery_9_6",
      "x-dynamic": "false",
      children: "Discovery"
    }, void 0, false, {
      fileName: _jsxFileName,
      lineNumber: 9,
      columnNumber: 7
    }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_5__.jsxDEV)("h2", {
      className: "mx-auto mt-4 max-w-3xl font-display text-4xl font-bold leading-[1.02] tracking-tight text-white sm:text-6xl",
      "x-file-name": "SearchDiscovery",
      "x-line-number": "10",
      "x-column": "6",
      "x-component": "h2",
      "x-id": "SearchDiscovery_10_6",
      "x-dynamic": "false",
      children: ["What should the hound ", /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_5__.jsxDEV)("span", {
        className: "font-serif font-normal italic text-emerald-300",
        "x-file-name": "SearchDiscovery",
        "x-line-number": "11",
        "x-column": "30",
        "x-component": "span",
        "x-id": "SearchDiscovery_11_30",
        "x-dynamic": "false",
        children: "fetch"
      }, void 0, false, {
        fileName: _jsxFileName,
        lineNumber: 11,
        columnNumber: 31
      }, undefined), "?"]
    }, void 0, true, {
      fileName: _jsxFileName,
      lineNumber: 10,
      columnNumber: 7
    }, undefined)]
  }, void 0, true, {
    fileName: _jsxFileName,
    lineNumber: 8,
    columnNumber: 5
  }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_5__.jsxDEV)(_atoms__WEBPACK_IMPORTED_MODULE_4__.Reveal, {
    delay: 0.1,
    className: "relative mx-auto mt-12 max-w-3xl",
    "x-file-name": "SearchDiscovery",
    "x-line-number": "14",
    "x-column": "4",
    "x-component": "Reveal",
    "x-id": "SearchDiscovery_14_4",
    "x-dynamic": "true",
    children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_5__.jsxDEV)("div", {
      className: "pointer-events-none absolute inset-x-10 -bottom-6 h-16 rounded-full bg-emerald-500/20 blur-3xl",
      "x-file-name": "SearchDiscovery",
      "x-line-number": "15",
      "x-column": "6",
      "x-component": "div",
      "x-id": "SearchDiscovery_15_6",
      "x-dynamic": "false"
    }, void 0, false, {
      fileName: _jsxFileName,
      lineNumber: 15,
      columnNumber: 7
    }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_5__.jsxDEV)("label", {
      className: "group relative flex items-center gap-4 rounded-full border border-white/10 bg-white/[0.05] py-2.5 pl-7 pr-2.5 shadow-[0_30px_80px_-20px_rgba(0,0,0,0.8)] backdrop-blur-xl transition-colors duration-300 focus-within:border-emerald-400/50 focus-within:bg-white/[0.07]",
      "x-file-name": "SearchDiscovery",
      "x-line-number": "16",
      "x-column": "6",
      "x-component": "label",
      "x-id": "SearchDiscovery_16_6",
      "x-dynamic": "true",
      "x-source-type": "computed",
      "x-source-editable": "false",
      children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_5__.jsxDEV)(lucide_react__WEBPACK_IMPORTED_MODULE_1__["default"], {
        className: "h-5 w-5 shrink-0 text-slate-400 transition-colors group-focus-within:text-emerald-300"
      }, void 0, false, {
        fileName: _jsxFileName,
        lineNumber: 17,
        columnNumber: 9
      }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_5__.jsxDEV)("input", {
        value: query,
        onChange: e => setQuery(e.target.value),
        placeholder: "Search RTX 4080, MacBook Air, Court Classic\u2026",
        className: "min-w-0 flex-1 bg-transparent py-3 text-base text-white placeholder:text-slate-500 focus:outline-none sm:text-lg",
        "data-testid": "search-input",
        "x-file-name": "SearchDiscovery",
        "x-line-number": "18",
        "x-column": "8",
        "x-component": "input",
        "x-id": "SearchDiscovery_18_8",
        "x-dynamic": "false"
      }, void 0, false, {
        fileName: _jsxFileName,
        lineNumber: 18,
        columnNumber: 9
      }, undefined), query && /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_5__.jsxDEV)("button", {
        onClick: () => setQuery(""),
        className: "rounded-full p-2 text-slate-400 hover:bg-white/10 hover:text-white",
        "data-testid": "search-clear-btn",
        "aria-label": "Clear",
        "x-file-name": "SearchDiscovery",
        "x-line-number": "26",
        "x-column": "10",
        "x-component": "button",
        "x-id": "SearchDiscovery_26_10",
        "x-dynamic": "false",
        children: /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_5__.jsxDEV)(lucide_react__WEBPACK_IMPORTED_MODULE_2__["default"], {
          className: "h-4 w-4"
        }, void 0, false, {
          fileName: _jsxFileName,
          lineNumber: 27,
          columnNumber: 13
        }, undefined)
      }, void 0, false, {
        fileName: _jsxFileName,
        lineNumber: 26,
        columnNumber: 11
      }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_5__.jsxDEV)("span", {
        className: "hidden rounded-full bg-white px-5 py-3 text-sm font-semibold text-[#0A0B0E] sm:block",
        "data-testid": "search-result-count",
        "x-file-name": "SearchDiscovery",
        "x-line-number": "30",
        "x-column": "8",
        "x-component": "span",
        "x-id": "SearchDiscovery_30_8",
        "x-dynamic": "true",
        "x-source-type": "prop",
        "x-source-var": "count",
        "x-source-editable": "false",
        children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_5__.jsxDEV)("span", {
          "data-ve-dynamic": "true",
          "x-excluded": "true",
          style: {
            display: "contents"
          },
          "x-file-name": "SearchDiscovery",
          "x-line-number": "30",
          "x-column": "8",
          "x-component": "span",
          "x-id": "SearchDiscovery_30_8_expr0",
          "x-dynamic": "true",
          "x-source-type": "prop",
          "x-source-var": "count",
          "x-source-editable": "false",
          children: count
        }, void 0, false), " drops"]
      }, void 0, true, {
        fileName: _jsxFileName,
        lineNumber: 30,
        columnNumber: 9
      }, undefined)]
    }, void 0, true, {
      fileName: _jsxFileName,
      lineNumber: 16,
      columnNumber: 7
    }, undefined)]
  }, void 0, true, {
    fileName: _jsxFileName,
    lineNumber: 14,
    columnNumber: 5
  }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_5__.jsxDEV)(_atoms__WEBPACK_IMPORTED_MODULE_4__.Reveal, {
    delay: 0.2,
    className: "mt-7 flex flex-wrap justify-center gap-2.5",
    "x-file-name": "SearchDiscovery",
    "x-line-number": "33",
    "x-column": "4",
    "x-component": "Reveal",
    "x-id": "SearchDiscovery_33_4",
    "x-dynamic": "true",
    "x-source-type": "computed",
    "x-source-editable": "false",
    children: _data__WEBPACK_IMPORTED_MODULE_3__.FILTERS.map(f => {
      const active = filter === f.id;
      return /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_5__.jsxDEV)(framer_motion__WEBPACK_IMPORTED_MODULE_0__.motion.button, {
        whileHover: {
          y: -2
        },
        whileTap: {
          scale: 0.94
        },
        onClick: () => setFilter(f.id),
        className: `relative rounded-full border px-4 py-2 text-sm font-medium transition-colors duration-300 ${active ? "border-transparent text-[#04140D]" : "border-white/10 text-slate-300 hover:border-white/25 hover:text-white"}`,
        "data-testid": `filter-tag-${f.id}`,
        "x-file-name": "SearchDiscovery",
        "x-line-number": "37",
        "x-column": "10",
        "x-component": "button",
        "x-id": "SearchDiscovery_37_10",
        "x-dynamic": "true",
        "x-source-type": "computed",
        "x-source-editable": "false",
        children: [active && /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_5__.jsxDEV)(framer_motion__WEBPACK_IMPORTED_MODULE_0__.motion.span, {
          layoutId: "filter-pill",
          className: "absolute inset-0 rounded-full bg-emerald-400",
          transition: {
            type: "spring",
            stiffness: 420,
            damping: 32
          },
          "x-file-name": "SearchDiscovery",
          "x-line-number": "45",
          "x-column": "23",
          "x-component": "span",
          "x-id": "SearchDiscovery_45_23",
          "x-dynamic": "false"
        }, void 0, false, {
          fileName: _jsxFileName,
          lineNumber: 45,
          columnNumber: 24
        }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_5__.jsxDEV)("span", {
          className: "relative",
          "x-file-name": "SearchDiscovery",
          "x-line-number": "46",
          "x-column": "12",
          "x-component": "span",
          "x-id": "SearchDiscovery_46_12",
          "x-dynamic": "true",
          "x-source-type": "static-imported",
          "x-source-var": "FILTERS",
          "x-source-file": "./data",
          "x-source-file-abs": "/app/frontend/src/components/pricehound/data.js",
          "x-source-line": "99",
          "x-source-path": "label",
          "x-source-editable": "true",
          "x-array-var": "FILTERS",
          "x-array-file": "./data",
          "x-array-line": "99",
          "x-array-item-param": "f",
          children: f.label
        }, void 0, false, {
          fileName: _jsxFileName,
          lineNumber: 46,
          columnNumber: 13
        }, undefined)]
      }, f.id, true, {
        fileName: _jsxFileName,
        lineNumber: 37,
        columnNumber: 11
      }, undefined);
    })
  }, void 0, false, {
    fileName: _jsxFileName,
    lineNumber: 33,
    columnNumber: 5
  }, undefined)]
}, void 0, true, {
  fileName: _jsxFileName,
  lineNumber: 7,
  columnNumber: 3
}, undefined);
_c = SearchDiscovery;
var _c;
__webpack_require__.$Refresh$.register(_c, "SearchDiscovery");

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
