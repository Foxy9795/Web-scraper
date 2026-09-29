components/pricehound/cards/FlashCard.jsx"
/*!*******************************************************!*\
  !*** ./src/components/pricehound/cards/FlashCard.jsx ***!
  \*******************************************************/
(module, __webpack_exports__, __webpack_require__) {

"use strict";
__webpack_require__.r(__webpack_exports__);
/* harmony export */ __webpack_require__.d(__webpack_exports__, {
/* harmony export */   FlashCard: () => (/* binding */ FlashCard)
/* harmony export */ });
/* harmony import */ var framer_motion__WEBPACK_IMPORTED_MODULE_0__ = __webpack_require__(/*! framer-motion */ "./node_modules/framer-motion/dist/es/components/AnimatePresence/index.mjs");
/* harmony import */ var framer_motion__WEBPACK_IMPORTED_MODULE_1__ = __webpack_require__(/*! framer-motion */ "./node_modules/framer-motion/dist/es/render/components/motion/proxy.mjs");
/* harmony import */ var lucide_react__WEBPACK_IMPORTED_MODULE_2__ = __webpack_require__(/*! lucide-react */ "./node_modules/lucide-react/dist/esm/icons/check.js");
/* harmony import */ var lucide_react__WEBPACK_IMPORTED_MODULE_3__ = __webpack_require__(/*! lucide-react */ "./node_modules/lucide-react/dist/esm/icons/plus.js");
/* harmony import */ var lucide_react__WEBPACK_IMPORTED_MODULE_4__ = __webpack_require__(/*! lucide-react */ "./node_modules/lucide-react/dist/esm/icons/timer.js");
/* harmony import */ var lucide_react__WEBPACK_IMPORTED_MODULE_5__ = __webpack_require__(/*! lucide-react */ "./node_modules/lucide-react/dist/esm/icons/zap.js");
/* harmony import */ var react__WEBPACK_IMPORTED_MODULE_6__ = __webpack_require__(/*! react */ "./node_modules/react/index.js");
/* harmony import */ var react__WEBPACK_IMPORTED_MODULE_6___default = /*#__PURE__*/__webpack_require__.n(react__WEBPACK_IMPORTED_MODULE_6__);
/* harmony import */ var _data__WEBPACK_IMPORTED_MODULE_7__ = __webpack_require__(/*! ../data */ "./src/components/pricehound/data.js");
/* harmony import */ var _atoms__WEBPACK_IMPORTED_MODULE_8__ = __webpack_require__(/*! ../atoms */ "./src/components/pricehound/atoms.jsx");
/* harmony import */ var _PriceHoundContext__WEBPACK_IMPORTED_MODULE_9__ = __webpack_require__(/*! ../PriceHoundContext */ "./src/components/pricehound/PriceHoundContext.jsx");
/* harmony import */ var _CardShell__WEBPACK_IMPORTED_MODULE_10__ = __webpack_require__(/*! ./CardShell */ "./src/components/pricehound/cards/CardShell.jsx");
/* harmony import */ var react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__ = __webpack_require__(/*! react/jsx-dev-runtime */ "./node_modules/react/jsx-dev-runtime.js");
/* provided dependency */ var __react_refresh_utils__ = __webpack_require__(/*! ./node_modules/@pmmmwh/react-refresh-webpack-plugin/lib/runtime/RefreshUtils.js */ "./node_modules/@pmmmwh/react-refresh-webpack-plugin/lib/runtime/RefreshUtils.js");
__webpack_require__.$Refresh$.runtime = __webpack_require__(/*! ./node_modules/react-refresh/runtime.js */ "./node_modules/react-refresh/runtime.js");

var _jsxFileName = "/app/frontend/src/components/pricehound/cards/FlashCard.jsx",
  _s = __webpack_require__.$Refresh$.signature();








const pad = n => String(n).padStart(2, "0");
const Digit = ({
  v
}) => /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("span", {
  className: "relative inline-block h-[1.25em] w-[1.3em] overflow-hidden align-middle",
  "x-file-name": "FlashCard",
  "x-line-number": "12",
  "x-column": "2",
  "x-component": "span",
  "x-id": "FlashCard_12_2",
  "x-dynamic": "false",
  children: /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)(framer_motion__WEBPACK_IMPORTED_MODULE_0__.AnimatePresence, {
    initial: false,
    "x-file-name": "FlashCard",
    "x-line-number": "13",
    "x-column": "4",
    "x-component": "AnimatePresence",
    "x-id": "FlashCard_13_4",
    "x-dynamic": "false",
    children: /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)(framer_motion__WEBPACK_IMPORTED_MODULE_1__.motion.span, {
      initial: {
        y: "-100%"
      },
      animate: {
        y: 0
      },
      exit: {
        y: "100%"
      },
      transition: {
        duration: 0.35,
        ease: [0.22, 1, 0.36, 1]
      },
      className: "absolute inset-0 text-center leading-[1.25em]",
      "x-file-name": "FlashCard",
      "x-line-number": "14",
      "x-column": "6",
      "x-component": "span",
      "x-id": "FlashCard_14_6",
      "x-dynamic": "true",
      "x-source-type": "prop",
      "x-source-var": "v",
      "x-source-editable": "false",
      children: v
    }, v, false, {
      fileName: _jsxFileName,
      lineNumber: 14,
      columnNumber: 7
    }, undefined)
  }, void 0, false, {
    fileName: _jsxFileName,
    lineNumber: 13,
    columnNumber: 5
  }, undefined)
}, void 0, false, {
  fileName: _jsxFileName,
  lineNumber: 12,
  columnNumber: 3
}, undefined);
_c = Digit;
const FlashCard = ({
  p
}) => {
  _s();
  const {
    track,
    isTracked
  } = (0,_PriceHoundContext__WEBPACK_IMPORTED_MODULE_9__.usePH)();
  const on = isTracked(p.id);
  const [left, setLeft] = (0,react__WEBPACK_IMPORTED_MODULE_6__.useState)(p.endsIn);
  const [stock, setStock] = (0,react__WEBPACK_IMPORTED_MODULE_6__.useState)(p.stock);
  (0,react__WEBPACK_IMPORTED_MODULE_6__.useEffect)(() => {
    const t = setInterval(() => setLeft(s => s > 0 ? s - 1 : p.endsIn), 1000);
    const s = setInterval(() => setStock(v => v > 2 && Math.random() < 0.35 ? v - 1 : v), 9000);
    return () => {
      clearInterval(t);
      clearInterval(s);
    };
  }, [p.endsIn]);
  const h = Math.floor(left / 3600),
    m = Math.floor(left % 3600 / 60),
    sec = left % 60;
  const low = stock <= 6;
  return /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)(_CardShell__WEBPACK_IMPORTED_MODULE_10__.CardShell, {
    accent: "amber",
    testId: "bento-card-compact-flash",
    className: "flex flex-col p-4 sm:p-5",
    "x-file-name": "FlashCard",
    "x-line-number": "33",
    "x-column": "4",
    "x-component": "CardShell",
    "x-id": "FlashCard_33_4",
    "x-dynamic": "true",
    children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("div", {
      className: "flex items-center justify-between",
      "x-file-name": "FlashCard",
      "x-line-number": "34",
      "x-column": "6",
      "x-component": "div",
      "x-id": "FlashCard_34_6",
      "x-dynamic": "false",
      children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("span", {
        className: "flex items-center gap-1.5 rounded-full bg-amber-400/15 px-2.5 py-1 font-display text-xs font-bold text-amber-300 ring-1 ring-amber-400/30",
        "data-testid": `flash-countdown-${p.id}`,
        "x-file-name": "FlashCard",
        "x-line-number": "35",
        "x-column": "8",
        "x-component": "span",
        "x-id": "FlashCard_35_8",
        "x-dynamic": "false",
        children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)(lucide_react__WEBPACK_IMPORTED_MODULE_4__["default"], {
          className: "h-3.5 w-3.5 animate-pulse",
          "x-file-name": "FlashCard",
          "x-line-number": "36",
          "x-column": "10",
          "x-component": "Timer",
          "x-id": "FlashCard_36_10",
          "x-dynamic": "false"
        }, void 0, false, {
          fileName: _jsxFileName,
          lineNumber: 36,
          columnNumber: 11
        }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)(Digit, {
          v: pad(h),
          "x-file-name": "FlashCard",
          "x-line-number": "37",
          "x-column": "10",
          "x-component": "Digit",
          "x-id": "FlashCard_37_10",
          "x-dynamic": "false"
        }, void 0, false, {
          fileName: _jsxFileName,
          lineNumber: 37,
          columnNumber: 11
        }, undefined), ":", /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)(Digit, {
          v: pad(m),
          "x-file-name": "FlashCard",
          "x-line-number": "37",
          "x-column": "31",
          "x-component": "Digit",
          "x-id": "FlashCard_37_31",
          "x-dynamic": "false"
        }, void 0, false, {
          fileName: _jsxFileName,
          lineNumber: 37,
          columnNumber: 32
        }, undefined), ":", /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)(Digit, {
          v: pad(sec),
          "x-file-name": "FlashCard",
          "x-line-number": "37",
          "x-column": "52",
          "x-component": "Digit",
          "x-id": "FlashCard_37_52",
          "x-dynamic": "false"
        }, void 0, false, {
          fileName: _jsxFileName,
          lineNumber: 37,
          columnNumber: 53
        }, undefined)]
      }, void 0, true, {
        fileName: _jsxFileName,
        lineNumber: 35,
        columnNumber: 9
      }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("span", {
        className: "flex items-center gap-1 text-[11px] font-semibold uppercase tracking-[0.14em] text-amber-300/90",
        "x-file-name": "FlashCard",
        "x-line-number": "39",
        "x-column": "8",
        "x-component": "span",
        "x-id": "FlashCard_39_8",
        "x-dynamic": "false",
        children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)(lucide_react__WEBPACK_IMPORTED_MODULE_5__["default"], {
          className: "h-3.5 w-3.5 fill-amber-300",
          "x-file-name": "FlashCard",
          "x-line-number": "39",
          "x-column": "122",
          "x-component": "Zap",
          "x-id": "FlashCard_39_122",
          "x-dynamic": "false"
        }, void 0, false, {
          fileName: _jsxFileName,
          lineNumber: 39,
          columnNumber: 123
        }, undefined), " Flash"]
      }, void 0, true, {
        fileName: _jsxFileName,
        lineNumber: 39,
        columnNumber: 9
      }, undefined)]
    }, void 0, true, {
      fileName: _jsxFileName,
      lineNumber: 34,
      columnNumber: 7
    }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("div", {
      className: "mt-4 flex min-h-0 flex-1 gap-4",
      "x-file-name": "FlashCard",
      "x-line-number": "41",
      "x-column": "6",
      "x-component": "div",
      "x-id": "FlashCard_41_6",
      "x-dynamic": "false",
      children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)(_atoms__WEBPACK_IMPORTED_MODULE_8__.ProductPod, {
        src: p.image,
        alt: p.name,
        className: "aspect-square w-[42%] shrink-0 self-start",
        imgClassName: "p-3 transition-transform duration-700 group-hover:scale-110",
        "x-file-name": "FlashCard",
        "x-line-number": "42",
        "x-column": "8",
        "x-component": "ProductPod",
        "x-id": "FlashCard_42_8",
        "x-dynamic": "true"
      }, void 0, false, {
        fileName: _jsxFileName,
        lineNumber: 42,
        columnNumber: 9
      }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("div", {
        className: "flex min-w-0 flex-1 flex-col",
        "x-file-name": "FlashCard",
        "x-line-number": "43",
        "x-column": "8",
        "x-component": "div",
        "x-id": "FlashCard_43_8",
        "x-dynamic": "false",
        children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("div", {
          className: "flex items-center gap-1.5 text-[11px] text-slate-400",
          "x-file-name": "FlashCard",
          "x-line-number": "44",
          "x-column": "10",
          "x-component": "div",
          "x-id": "FlashCard_44_10",
          "x-dynamic": "true",
          "x-source-type": "static-imported",
          "x-source-var": "STORES",
          "x-source-file": "../data",
          "x-source-file-abs": "/app/frontend/src/components/pricehound/data.js",
          "x-source-line": "18",
          "x-source-path": "name",
          "x-source-editable": "true",
          children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)(_atoms__WEBPACK_IMPORTED_MODULE_8__.StoreMark, {
            id: p.stores[0].id,
            size: 16,
            "x-file-name": "FlashCard",
            "x-line-number": "44",
            "x-column": "80",
            "x-component": "StoreMark",
            "x-id": "FlashCard_44_80",
            "x-dynamic": "true"
          }, void 0, false, {
            fileName: _jsxFileName,
            lineNumber: 44,
            columnNumber: 81
          }, undefined), _data__WEBPACK_IMPORTED_MODULE_7__.STORES[p.stores[0].id].name]
        }, void 0, true, {
          fileName: _jsxFileName,
          lineNumber: 44,
          columnNumber: 11
        }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("h3", {
          className: "mt-1 line-clamp-2 font-display text-lg font-bold leading-tight tracking-tight text-white",
          "x-file-name": "FlashCard",
          "x-line-number": "45",
          "x-column": "10",
          "x-component": "h3",
          "x-id": "FlashCard_45_10",
          "x-dynamic": "true",
          "x-source-type": "prop",
          "x-source-var": "p",
          "x-source-path": "name",
          "x-source-editable": "false",
          children: p.name
        }, void 0, false, {
          fileName: _jsxFileName,
          lineNumber: 45,
          columnNumber: 11
        }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)(_atoms__WEBPACK_IMPORTED_MODULE_8__.Price, {
          usd: p.price,
          className: "mt-2 font-display text-2xl font-extrabold text-white",
          "x-file-name": "FlashCard",
          "x-line-number": "46",
          "x-column": "10",
          "x-component": "Price",
          "x-id": "FlashCard_46_10",
          "x-dynamic": "true"
        }, void 0, false, {
          fileName: _jsxFileName,
          lineNumber: 46,
          columnNumber: 11
        }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)(_atoms__WEBPACK_IMPORTED_MODULE_8__.Price, {
          usd: p.msrp,
          className: "text-xs text-slate-500 line-through",
          "x-file-name": "FlashCard",
          "x-line-number": "47",
          "x-column": "10",
          "x-component": "Price",
          "x-id": "FlashCard_47_10",
          "x-dynamic": "true"
        }, void 0, false, {
          fileName: _jsxFileName,
          lineNumber: 47,
          columnNumber: 11
        }, undefined)]
      }, void 0, true, {
        fileName: _jsxFileName,
        lineNumber: 43,
        columnNumber: 9
      }, undefined)]
    }, void 0, true, {
      fileName: _jsxFileName,
      lineNumber: 41,
      columnNumber: 7
    }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("div", {
      className: "mt-4",
      "x-file-name": "FlashCard",
      "x-line-number": "50",
      "x-column": "6",
      "x-component": "div",
      "x-id": "FlashCard_50_6",
      "x-dynamic": "false",
      children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("div", {
        className: "flex items-center justify-between text-xs",
        "x-file-name": "FlashCard",
        "x-line-number": "51",
        "x-column": "8",
        "x-component": "div",
        "x-id": "FlashCard_51_8",
        "x-dynamic": "false",
        children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("span", {
          className: low ? "font-semibold text-amber-300" : "text-slate-400",
          "data-testid": `flash-stock-${p.id}`,
          "x-file-name": "FlashCard",
          "x-line-number": "52",
          "x-column": "10",
          "x-component": "span",
          "x-id": "FlashCard_52_10",
          "x-dynamic": "true",
          "x-source-type": "computed",
          "x-source-editable": "false",
          children: low ? `Only ${stock} left` : `${stock} in stock`
        }, void 0, false, {
          fileName: _jsxFileName,
          lineNumber: 52,
          columnNumber: 11
        }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)(_atoms__WEBPACK_IMPORTED_MODULE_8__.SavingsBadge, {
          pct: (0,_data__WEBPACK_IMPORTED_MODULE_7__.dropPct)(p),
          size: "sm",
          tone: "amber",
          "x-file-name": "FlashCard",
          "x-line-number": "53",
          "x-column": "10",
          "x-component": "SavingsBadge",
          "x-id": "FlashCard_53_10",
          "x-dynamic": "true"
        }, void 0, false, {
          fileName: _jsxFileName,
          lineNumber: 53,
          columnNumber: 11
        }, undefined)]
      }, void 0, true, {
        fileName: _jsxFileName,
        lineNumber: 51,
        columnNumber: 9
      }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("div", {
        className: "mt-2 flex items-center gap-3",
        "x-file-name": "FlashCard",
        "x-line-number": "55",
        "x-column": "8",
        "x-component": "div",
        "x-id": "FlashCard_55_8",
        "x-dynamic": "false",
        children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("div", {
          className: "h-1.5 flex-1 overflow-hidden rounded-full bg-white/[0.07]",
          "x-file-name": "FlashCard",
          "x-line-number": "56",
          "x-column": "10",
          "x-component": "div",
          "x-id": "FlashCard_56_10",
          "x-dynamic": "false",
          children: /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)(framer_motion__WEBPACK_IMPORTED_MODULE_1__.motion.div, {
            animate: {
              width: `${Math.min(100, stock / 35 * 100)}%`
            },
            transition: {
              duration: 0.8
            },
            className: "h-full rounded-full bg-gradient-to-r from-amber-500 to-amber-300",
            "x-file-name": "FlashCard",
            "x-line-number": "57",
            "x-column": "12",
            "x-component": "div",
            "x-id": "FlashCard_57_12",
            "x-dynamic": "false"
          }, void 0, false, {
            fileName: _jsxFileName,
            lineNumber: 57,
            columnNumber: 13
          }, undefined)
        }, void 0, false, {
          fileName: _jsxFileName,
          lineNumber: 56,
          columnNumber: 11
        }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)(framer_motion__WEBPACK_IMPORTED_MODULE_1__.motion.button, {
          whileTap: {
            scale: 0.85
          },
          onClick: () => track({
            id: p.id,
            name: p.name,
            price: p.price,
            image: p.image,
            store: _data__WEBPACK_IMPORTED_MODULE_7__.STORES[p.stores[0].id].name
          }),
          className: `flex h-8 w-8 items-center justify-center rounded-full transition-colors ${on ? "bg-emerald-400 text-[#04140D]" : "bg-white/[0.07] text-white hover:bg-white hover:text-black"}`,
          "data-testid": `flash-track-btn-${p.id}`,
          "aria-label": "Track",
          "x-file-name": "FlashCard",
          "x-line-number": "59",
          "x-column": "10",
          "x-component": "button",
          "x-id": "FlashCard_59_10",
          "x-dynamic": "true",
          "x-source-type": "computed",
          "x-source-editable": "false",
          children: on ? /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)(lucide_react__WEBPACK_IMPORTED_MODULE_2__["default"], {
            className: "h-4 w-4",
            strokeWidth: 3
          }, void 0, false, {
            fileName: _jsxFileName,
            lineNumber: 60,
            columnNumber: 19
          }, undefined) : /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)(lucide_react__WEBPACK_IMPORTED_MODULE_3__["default"], {
            className: "h-4 w-4"
          }, void 0, false, {
            fileName: _jsxFileName,
            lineNumber: 60,
            columnNumber: 67
          }, undefined)
        }, void 0, false, {
          fileName: _jsxFileName,
          lineNumber: 59,
          columnNumber: 11
        }, undefined)]
      }, void 0, true, {
        fileName: _jsxFileName,
        lineNumber: 55,
        columnNumber: 9
      }, undefined)]
    }, void 0, true, {
      fileName: _jsxFileName,
      lineNumber: 50,
      columnNumber: 7
    }, undefined)]
  }, void 0, true, {
    fileName: _jsxFileName,
    lineNumber: 33,
    columnNumber: 5
  }, undefined);
};
_s(FlashCard, "z/Q/dCpet42FRBgCzn5vb5yM29U=", false, function () {
  return [_PriceHoundContext__WEBPACK_IMPORTED_MODULE_9__.usePH];
});
_c2 = FlashCard;
var _c, _c2;
__webpack_require__.$Refresh$.register(_c, "Digit");
__webpack_require__.$Refresh$.register(_c2, "FlashCard");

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
