components/pricehound/BentoCatalog.jsx"
/*!****************************************************!*\
  !*** ./src/components/pricehound/BentoCatalog.jsx ***!
  \****************************************************/
(module, __webpack_exports__, __webpack_require__) {

"use strict";
__webpack_require__.r(__webpack_exports__);
/* harmony export */ __webpack_require__.d(__webpack_exports__, {
/* harmony export */   BentoCatalog: () => (/* binding */ BentoCatalog)
/* harmony export */ });
/* harmony import */ var framer_motion__WEBPACK_IMPORTED_MODULE_0__ = __webpack_require__(/*! framer-motion */ "./node_modules/framer-motion/dist/es/components/AnimatePresence/index.mjs");
/* harmony import */ var framer_motion__WEBPACK_IMPORTED_MODULE_1__ = __webpack_require__(/*! framer-motion */ "./node_modules/framer-motion/dist/es/render/components/motion/proxy.mjs");
/* harmony import */ var lucide_react__WEBPACK_IMPORTED_MODULE_2__ = __webpack_require__(/*! lucide-react */ "./node_modules/lucide-react/dist/esm/icons/search-x.js");
/* harmony import */ var _atoms__WEBPACK_IMPORTED_MODULE_3__ = __webpack_require__(/*! ./atoms */ "./src/components/pricehound/atoms.jsx");
/* harmony import */ var _cards_WideCard__WEBPACK_IMPORTED_MODULE_4__ = __webpack_require__(/*! ./cards/WideCard */ "./src/components/pricehound/cards/WideCard.jsx");
/* harmony import */ var _cards_TallCard__WEBPACK_IMPORTED_MODULE_5__ = __webpack_require__(/*! ./cards/TallCard */ "./src/components/pricehound/cards/TallCard.jsx");
/* harmony import */ var _cards_FlashCard__WEBPACK_IMPORTED_MODULE_6__ = __webpack_require__(/*! ./cards/FlashCard */ "./src/components/pricehound/cards/FlashCard.jsx");
/* harmony import */ var react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__ = __webpack_require__(/*! react/jsx-dev-runtime */ "./node_modules/react/jsx-dev-runtime.js");
/* provided dependency */ var __react_refresh_utils__ = __webpack_require__(/*! ./node_modules/@pmmmwh/react-refresh-webpack-plugin/lib/runtime/RefreshUtils.js */ "./node_modules/@pmmmwh/react-refresh-webpack-plugin/lib/runtime/RefreshUtils.js");
__webpack_require__.$Refresh$.runtime = __webpack_require__(/*! ./node_modules/react-refresh/runtime.js */ "./node_modules/react-refresh/runtime.js");

var _jsxFileName = "/app/frontend/src/components/pricehound/BentoCatalog.jsx";







// Groups of 4 tile perfectly on a 12-col grid: A(8)+B(4x2) / C(4)+C(4), mirrored on alternating groups.

const assign = list => {
  const full = Math.floor(list.length / 4) * 4;
  return list.map((p, i) => {
    if (i < full) {
      const k = i % 4;
      const mirror = Math.floor(i / 4) % 2 === 1;
      if (k === 0) return {
        p,
        type: mirror ? "B" : "A"
      };
      if (k === 1) return {
        p,
        type: mirror ? "A" : "B"
      };
      return {
        p,
        type: "C"
      };
    }
    const rest = list.length - full;
    if (rest === 1) return {
      p,
      type: "A",
      span: "lg:col-span-12"
    };
    if (rest === 2) return {
      p,
      type: i === full ? "A" : "C"
    };
    return {
      p,
      type: "C"
    };
  });
};
const SPAN = {
  A: "md:col-span-2 lg:col-span-8",
  B: "md:row-span-2 lg:col-span-4 lg:row-span-2",
  C: "lg:col-span-4"
};
const CARD = {
  A: _cards_WideCard__WEBPACK_IMPORTED_MODULE_4__.WideCard,
  B: _cards_TallCard__WEBPACK_IMPORTED_MODULE_5__.TallCard,
  C: _cards_FlashCard__WEBPACK_IMPORTED_MODULE_6__.FlashCard
};
const BentoCatalog = ({
  products
}) => {
  const cells = assign(products);
  return /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)("section", {
    className: "relative mx-auto max-w-[1400px] px-5 pb-10 pt-20 sm:px-8",
    "data-testid": "bento-catalog",
    "x-file-name": "BentoCatalog",
    "x-line-number": "36",
    "x-column": "4",
    "x-component": "section",
    "x-id": "BentoCatalog_36_4",
    "x-dynamic": "true",
    "x-source-type": "computed",
    "x-source-editable": "false",
    children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)(_atoms__WEBPACK_IMPORTED_MODULE_3__.Reveal, {
      className: "mb-10 flex flex-wrap items-end justify-between gap-4",
      "x-file-name": "BentoCatalog",
      "x-line-number": "37",
      "x-column": "6",
      "x-component": "Reveal",
      "x-id": "BentoCatalog_37_6",
      "x-dynamic": "true",
      children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)("h2", {
        className: "font-display text-4xl font-bold tracking-tight text-white sm:text-5xl",
        "x-file-name": "BentoCatalog",
        "x-line-number": "38",
        "x-column": "8",
        "x-component": "h2",
        "x-id": "BentoCatalog_38_8",
        "x-dynamic": "false",
        children: ["The ", /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)("span", {
          className: "font-serif font-normal italic",
          "x-file-name": "BentoCatalog",
          "x-line-number": "39",
          "x-column": "14",
          "x-component": "span",
          "x-id": "BentoCatalog_39_14",
          "x-dynamic": "false",
          children: "Catalog"
        }, void 0, false, {
          fileName: _jsxFileName,
          lineNumber: 39,
          columnNumber: 15
        }, undefined)]
      }, void 0, true, {
        fileName: _jsxFileName,
        lineNumber: 38,
        columnNumber: 9
      }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)("p", {
        className: "max-w-sm text-sm text-slate-400",
        "x-file-name": "BentoCatalog",
        "x-line-number": "41",
        "x-column": "8",
        "x-component": "p",
        "x-id": "BentoCatalog_41_8",
        "x-dynamic": "false",
        children: "Every price below was verified in the last 15 minutes across major retailers. Spreads update live."
      }, void 0, false, {
        fileName: _jsxFileName,
        lineNumber: 41,
        columnNumber: 9
      }, undefined)]
    }, void 0, true, {
      fileName: _jsxFileName,
      lineNumber: 37,
      columnNumber: 7
    }, undefined), cells.length === 0 ? /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)("div", {
      className: "flex flex-col items-center gap-3 rounded-[28px] border border-dashed border-white/10 py-24 text-center",
      "data-testid": "catalog-empty",
      "x-file-name": "BentoCatalog",
      "x-line-number": "44",
      "x-column": "8",
      "x-component": "div",
      "x-id": "BentoCatalog_44_8",
      "x-dynamic": "false",
      children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)(lucide_react__WEBPACK_IMPORTED_MODULE_2__["default"], {
        className: "h-8 w-8 text-slate-500",
        "x-file-name": "BentoCatalog",
        "x-line-number": "45",
        "x-column": "10",
        "x-component": "SearchX",
        "x-id": "BentoCatalog_45_10",
        "x-dynamic": "false"
      }, void 0, false, {
        fileName: _jsxFileName,
        lineNumber: 45,
        columnNumber: 11
      }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)("p", {
        className: "font-display text-xl font-semibold text-white",
        "x-file-name": "BentoCatalog",
        "x-line-number": "46",
        "x-column": "10",
        "x-component": "p",
        "x-id": "BentoCatalog_46_10",
        "x-dynamic": "false",
        children: "The hound came back empty-pawed."
      }, void 0, false, {
        fileName: _jsxFileName,
        lineNumber: 46,
        columnNumber: 11
      }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)("p", {
        className: "text-sm text-slate-400",
        "x-file-name": "BentoCatalog",
        "x-line-number": "47",
        "x-column": "10",
        "x-component": "p",
        "x-id": "BentoCatalog_47_10",
        "x-dynamic": "false",
        children: "Try another search or filter."
      }, void 0, false, {
        fileName: _jsxFileName,
        lineNumber: 47,
        columnNumber: 11
      }, undefined)]
    }, void 0, true, {
      fileName: _jsxFileName,
      lineNumber: 44,
      columnNumber: 9
    }, undefined) : /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)(framer_motion__WEBPACK_IMPORTED_MODULE_1__.motion.div, {
      layout: true,
      className: "grid grid-flow-dense grid-cols-1 gap-5 md:grid-cols-2 lg:auto-rows-[312px] lg:grid-cols-12",
      "x-file-name": "BentoCatalog",
      "x-line-number": "50",
      "x-column": "8",
      "x-component": "div",
      "x-id": "BentoCatalog_50_8",
      "x-dynamic": "false",
      children: /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)(framer_motion__WEBPACK_IMPORTED_MODULE_0__.AnimatePresence, {
        mode: "popLayout",
        "x-file-name": "BentoCatalog",
        "x-line-number": "51",
        "x-column": "10",
        "x-component": "AnimatePresence",
        "x-id": "BentoCatalog_51_10",
        "x-dynamic": "true",
        "x-source-type": "computed",
        "x-source-editable": "false",
        children: cells.map(({
          p,
          type,
          span
        }, i) => {
          const Card = CARD[type];
          return /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)(framer_motion__WEBPACK_IMPORTED_MODULE_1__.motion.div, {
            layout: true,
            initial: {
              opacity: 0,
              y: 40
            },
            whileInView: {
              opacity: 1,
              y: 0
            },
            viewport: {
              once: true,
              margin: "-60px"
            },
            exit: {
              opacity: 0,
              scale: 0.96
            },
            transition: {
              duration: 0.8,
              delay: i % 4 * 0.08,
              ease: [0.22, 1, 0.36, 1]
            },
            className: `${span || SPAN[type]} min-h-0`,
            "x-file-name": "BentoCatalog",
            "x-line-number": "55",
            "x-column": "16",
            "x-component": "div",
            "x-id": "BentoCatalog_55_16",
            "x-dynamic": "false",
            children: /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)(Card, {
              p: p,
              "x-file-name": "BentoCatalog",
              "x-line-number": "65",
              "x-column": "18",
              "x-component": "Card",
              "x-id": "BentoCatalog_65_18",
              "x-dynamic": "true"
            }, void 0, false, {
              fileName: _jsxFileName,
              lineNumber: 65,
              columnNumber: 19
            }, undefined)
          }, p.id, false, {
            fileName: _jsxFileName,
            lineNumber: 55,
            columnNumber: 17
          }, undefined);
        })
      }, void 0, false, {
        fileName: _jsxFileName,
        lineNumber: 51,
        columnNumber: 11
      }, undefined)
    }, void 0, false, {
      fileName: _jsxFileName,
      lineNumber: 50,
      columnNumber: 9
    }, undefined)]
  }, void 0, true, {
    fileName: _jsxFileName,
    lineNumber: 36,
    columnNumber: 5
  }, undefined);
};
_c = BentoCatalog;
var _c;
__webpack_require__.$Refresh$.register(_c, "BentoCatalog");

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
