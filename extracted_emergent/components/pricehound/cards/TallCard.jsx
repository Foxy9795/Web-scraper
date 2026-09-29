components/pricehound/cards/TallCard.jsx"
/*!******************************************************!*\
  !*** ./src/components/pricehound/cards/TallCard.jsx ***!
  \******************************************************/
(module, __webpack_exports__, __webpack_require__) {

"use strict";
__webpack_require__.r(__webpack_exports__);
/* harmony export */ __webpack_require__.d(__webpack_exports__, {
/* harmony export */   TallCard: () => (/* binding */ TallCard)
/* harmony export */ });
/* harmony import */ var framer_motion__WEBPACK_IMPORTED_MODULE_0__ = __webpack_require__(/*! framer-motion */ "./node_modules/framer-motion/dist/es/render/components/motion/proxy.mjs");
/* harmony import */ var lucide_react__WEBPACK_IMPORTED_MODULE_1__ = __webpack_require__(/*! lucide-react */ "./node_modules/lucide-react/dist/esm/icons/sparkles.js");
/* harmony import */ var lucide_react__WEBPACK_IMPORTED_MODULE_2__ = __webpack_require__(/*! lucide-react */ "./node_modules/lucide-react/dist/esm/icons/bell-ring.js");
/* harmony import */ var react__WEBPACK_IMPORTED_MODULE_3__ = __webpack_require__(/*! react */ "./node_modules/react/index.js");
/* harmony import */ var react__WEBPACK_IMPORTED_MODULE_3___default = /*#__PURE__*/__webpack_require__.n(react__WEBPACK_IMPORTED_MODULE_3__);
/* harmony import */ var _ui_slider__WEBPACK_IMPORTED_MODULE_4__ = __webpack_require__(/*! ../../ui/slider */ "./src/components/ui/slider.jsx");
/* harmony import */ var _data__WEBPACK_IMPORTED_MODULE_5__ = __webpack_require__(/*! ../data */ "./src/components/pricehound/data.js");
/* harmony import */ var _atoms__WEBPACK_IMPORTED_MODULE_6__ = __webpack_require__(/*! ../atoms */ "./src/components/pricehound/atoms.jsx");
/* harmony import */ var _PriceHoundContext__WEBPACK_IMPORTED_MODULE_7__ = __webpack_require__(/*! ../PriceHoundContext */ "./src/components/pricehound/PriceHoundContext.jsx");
/* harmony import */ var _CardShell__WEBPACK_IMPORTED_MODULE_8__ = __webpack_require__(/*! ./CardShell */ "./src/components/pricehound/cards/CardShell.jsx");
/* harmony import */ var react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__ = __webpack_require__(/*! react/jsx-dev-runtime */ "./node_modules/react/jsx-dev-runtime.js");
/* provided dependency */ var __react_refresh_utils__ = __webpack_require__(/*! ./node_modules/@pmmmwh/react-refresh-webpack-plugin/lib/runtime/RefreshUtils.js */ "./node_modules/@pmmmwh/react-refresh-webpack-plugin/lib/runtime/RefreshUtils.js");
__webpack_require__.$Refresh$.runtime = __webpack_require__(/*! ./node_modules/react-refresh/runtime.js */ "./node_modules/react-refresh/runtime.js");

var _jsxFileName = "/app/frontend/src/components/pricehound/cards/TallCard.jsx",
  _s = __webpack_require__.$Refresh$.signature();









const TallCard = ({
  p
}) => {
  _s();
  const {
    track
  } = (0,_PriceHoundContext__WEBPACK_IMPORTED_MODULE_7__.usePH)();
  const lo = Math.round(p.low90 * 0.85);
  const [target, setTarget] = (0,react__WEBPACK_IMPORTED_MODULE_3__.useState)(Math.round(p.price * 0.92));
  const hi = Math.max(...p.history);
  const pos = (p.price - p.low90) / (hi - p.low90 || 1) * 100;
  const atLow = p.price <= p.low90;
  return /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)(_CardShell__WEBPACK_IMPORTED_MODULE_8__.CardShell, {
    testId: "bento-card-tall-feature",
    className: "flex flex-col p-4 sm:p-5",
    "x-file-name": "TallCard",
    "x-line-number": "19",
    "x-column": "4",
    "x-component": "CardShell",
    "x-id": "TallCard_19_4",
    "x-dynamic": "true",
    children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)(_atoms__WEBPACK_IMPORTED_MODULE_6__.ProductPod, {
      src: p.image,
      alt: p.name,
      className: "min-h-[240px] flex-1",
      imgClassName: "absolute inset-0 p-6 transition-transform duration-700 group-hover:scale-[1.07] group-hover:-rotate-2",
      "x-file-name": "TallCard",
      "x-line-number": "20",
      "x-column": "6",
      "x-component": "ProductPod",
      "x-id": "TallCard_20_6",
      "x-dynamic": "true",
      "x-source-type": "computed",
      "x-source-editable": "false",
      children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)("div", {
        className: "absolute left-3 top-3 z-10",
        "x-file-name": "TallCard",
        "x-line-number": "21",
        "x-column": "8",
        "x-component": "div",
        "x-id": "TallCard_21_8",
        "x-dynamic": "false",
        children: /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)(_atoms__WEBPACK_IMPORTED_MODULE_6__.SavingsBadge, {
          pct: (0,_data__WEBPACK_IMPORTED_MODULE_5__.dropPct)(p),
          size: "md",
          "x-file-name": "TallCard",
          "x-line-number": "21",
          "x-column": "52",
          "x-component": "SavingsBadge",
          "x-id": "TallCard_21_52",
          "x-dynamic": "true"
        }, void 0, false, {
          fileName: _jsxFileName,
          lineNumber: 21,
          columnNumber: 53
        }, undefined)
      }, void 0, false, {
        fileName: _jsxFileName,
        lineNumber: 21,
        columnNumber: 9
      }, undefined), atLow && /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)("span", {
        className: "absolute right-3 top-3 z-10 flex items-center gap-1 rounded-full bg-[#0A0B0E] px-2.5 py-1 text-[10px] font-semibold uppercase tracking-[0.12em] text-emerald-300",
        "data-testid": `tall-historic-low-${p.id}`,
        "x-file-name": "TallCard",
        "x-line-number": "23",
        "x-column": "10",
        "x-component": "span",
        "x-id": "TallCard_23_10",
        "x-dynamic": "false",
        children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)(lucide_react__WEBPACK_IMPORTED_MODULE_1__["default"], {
          className: "h-3 w-3",
          "x-file-name": "TallCard",
          "x-line-number": "24",
          "x-column": "12",
          "x-component": "Sparkles",
          "x-id": "TallCard_24_12",
          "x-dynamic": "false"
        }, void 0, false, {
          fileName: _jsxFileName,
          lineNumber: 24,
          columnNumber: 13
        }, undefined), " Historic low"]
      }, void 0, true, {
        fileName: _jsxFileName,
        lineNumber: 23,
        columnNumber: 11
      }, undefined)]
    }, void 0, true, {
      fileName: _jsxFileName,
      lineNumber: 20,
      columnNumber: 7
    }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)("div", {
      className: "mt-5",
      "x-file-name": "TallCard",
      "x-line-number": "28",
      "x-column": "6",
      "x-component": "div",
      "x-id": "TallCard_28_6",
      "x-dynamic": "false",
      children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)("span", {
        className: "text-[11px] uppercase tracking-[0.18em] text-slate-400",
        "x-file-name": "TallCard",
        "x-line-number": "29",
        "x-column": "8",
        "x-component": "span",
        "x-id": "TallCard_29_8",
        "x-dynamic": "true",
        "x-source-type": "prop",
        "x-source-var": "p",
        "x-source-path": "brand",
        "x-source-editable": "false",
        children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)("span", {
          "data-ve-dynamic": "true",
          "x-excluded": "true",
          style: {
            display: "contents"
          },
          "x-file-name": "TallCard",
          "x-line-number": "29",
          "x-column": "8",
          "x-component": "span",
          "x-id": "TallCard_29_8_expr0",
          "x-dynamic": "true",
          "x-source-type": "prop",
          "x-source-var": "p",
          "x-source-path": "brand",
          "x-source-editable": "false",
          children: p.brand
        }, void 0, false), " \xB7 ", /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)("span", {
          "data-ve-dynamic": "true",
          "x-excluded": "true",
          style: {
            display: "contents"
          },
          "x-file-name": "TallCard",
          "x-line-number": "29",
          "x-column": "8",
          "x-component": "span",
          "x-id": "TallCard_29_8_expr2",
          "x-dynamic": "true",
          "x-source-type": "static-imported",
          "x-source-var": "STORES",
          "x-source-file": "../data",
          "x-source-file-abs": "/app/frontend/src/components/pricehound/data.js",
          "x-source-line": "18",
          "x-source-path": "name",
          "x-source-editable": "true",
          children: _data__WEBPACK_IMPORTED_MODULE_5__.STORES[p.stores[0].id].name
        }, void 0, false)]
      }, void 0, true, {
        fileName: _jsxFileName,
        lineNumber: 29,
        columnNumber: 9
      }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)("h3", {
        className: "mt-1 font-display text-2xl font-bold leading-tight tracking-tight text-white",
        "x-file-name": "TallCard",
        "x-line-number": "30",
        "x-column": "8",
        "x-component": "h3",
        "x-id": "TallCard_30_8",
        "x-dynamic": "true",
        "x-source-type": "prop",
        "x-source-var": "p",
        "x-source-path": "name",
        "x-source-editable": "false",
        children: p.name
      }, void 0, false, {
        fileName: _jsxFileName,
        lineNumber: 30,
        columnNumber: 9
      }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)("div", {
        className: "mt-2 flex items-baseline gap-2",
        "x-file-name": "TallCard",
        "x-line-number": "31",
        "x-column": "8",
        "x-component": "div",
        "x-id": "TallCard_31_8",
        "x-dynamic": "false",
        children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)(_atoms__WEBPACK_IMPORTED_MODULE_6__.Price, {
          usd: p.price,
          className: "font-display text-3xl font-extrabold text-white",
          "x-file-name": "TallCard",
          "x-line-number": "32",
          "x-column": "10",
          "x-component": "Price",
          "x-id": "TallCard_32_10",
          "x-dynamic": "true"
        }, void 0, false, {
          fileName: _jsxFileName,
          lineNumber: 32,
          columnNumber: 11
        }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)(_atoms__WEBPACK_IMPORTED_MODULE_6__.Price, {
          usd: p.msrp,
          className: "text-sm text-slate-500 line-through",
          "x-file-name": "TallCard",
          "x-line-number": "33",
          "x-column": "10",
          "x-component": "Price",
          "x-id": "TallCard_33_10",
          "x-dynamic": "true"
        }, void 0, false, {
          fileName: _jsxFileName,
          lineNumber: 33,
          columnNumber: 11
        }, undefined)]
      }, void 0, true, {
        fileName: _jsxFileName,
        lineNumber: 31,
        columnNumber: 9
      }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)("div", {
        className: "mt-4",
        "x-file-name": "TallCard",
        "x-line-number": "35",
        "x-column": "8",
        "x-component": "div",
        "x-id": "TallCard_35_8",
        "x-dynamic": "false",
        children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)("div", {
          className: "flex justify-between text-[10px] uppercase tracking-[0.14em] text-slate-500",
          "x-file-name": "TallCard",
          "x-line-number": "36",
          "x-column": "10",
          "x-component": "div",
          "x-id": "TallCard_36_10",
          "x-dynamic": "false",
          children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)("span", {
            "x-file-name": "TallCard",
            "x-line-number": "36",
            "x-column": "103",
            "x-component": "span",
            "x-id": "TallCard_36_103",
            "x-dynamic": "false",
            children: "90d low"
          }, void 0, false, {
            fileName: _jsxFileName,
            lineNumber: 36,
            columnNumber: 104
          }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)("span", {
            "x-file-name": "TallCard",
            "x-line-number": "36",
            "x-column": "123",
            "x-component": "span",
            "x-id": "TallCard_36_123",
            "x-dynamic": "false",
            children: "90d high"
          }, void 0, false, {
            fileName: _jsxFileName,
            lineNumber: 36,
            columnNumber: 124
          }, undefined)]
        }, void 0, true, {
          fileName: _jsxFileName,
          lineNumber: 36,
          columnNumber: 11
        }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)("div", {
          className: "relative mt-1.5 h-1.5 rounded-full bg-gradient-to-r from-emerald-400 via-white/20 to-white/10",
          "x-file-name": "TallCard",
          "x-line-number": "37",
          "x-column": "10",
          "x-component": "div",
          "x-id": "TallCard_37_10",
          "x-dynamic": "false",
          children: /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)(framer_motion__WEBPACK_IMPORTED_MODULE_0__.motion.span, {
            initial: {
              left: "100%"
            },
            whileInView: {
              left: `${pos}%`
            },
            viewport: {
              once: true
            },
            transition: {
              duration: 1.2,
              ease: [0.22, 1, 0.36, 1]
            },
            className: "absolute top-1/2 h-3.5 w-3.5 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-[#0A0B0E] bg-white",
            "x-file-name": "TallCard",
            "x-line-number": "38",
            "x-column": "12",
            "x-component": "span",
            "x-id": "TallCard_38_12",
            "x-dynamic": "false"
          }, void 0, false, {
            fileName: _jsxFileName,
            lineNumber: 38,
            columnNumber: 13
          }, undefined)
        }, void 0, false, {
          fileName: _jsxFileName,
          lineNumber: 37,
          columnNumber: 11
        }, undefined)]
      }, void 0, true, {
        fileName: _jsxFileName,
        lineNumber: 35,
        columnNumber: 9
      }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)("div", {
        className: "mt-5 rounded-2xl border border-white/10 bg-white/[0.03] p-3.5",
        "x-file-name": "TallCard",
        "x-line-number": "41",
        "x-column": "8",
        "x-component": "div",
        "x-id": "TallCard_41_8",
        "x-dynamic": "false",
        children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)("div", {
          className: "flex items-center justify-between text-xs",
          "x-file-name": "TallCard",
          "x-line-number": "42",
          "x-column": "10",
          "x-component": "div",
          "x-id": "TallCard_42_10",
          "x-dynamic": "false",
          children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)("span", {
            className: "text-slate-400",
            "x-file-name": "TallCard",
            "x-line-number": "43",
            "x-column": "12",
            "x-component": "span",
            "x-id": "TallCard_43_12",
            "x-dynamic": "false",
            children: "Set price alert"
          }, void 0, false, {
            fileName: _jsxFileName,
            lineNumber: 43,
            columnNumber: 13
          }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)(_atoms__WEBPACK_IMPORTED_MODULE_6__.Price, {
            usd: target,
            className: "font-display text-sm font-bold text-emerald-300",
            testId: `tall-alert-value-${p.id}`,
            "x-file-name": "TallCard",
            "x-line-number": "44",
            "x-column": "12",
            "x-component": "Price",
            "x-id": "TallCard_44_12",
            "x-dynamic": "true"
          }, void 0, false, {
            fileName: _jsxFileName,
            lineNumber: 44,
            columnNumber: 13
          }, undefined)]
        }, void 0, true, {
          fileName: _jsxFileName,
          lineNumber: 42,
          columnNumber: 11
        }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)(_ui_slider__WEBPACK_IMPORTED_MODULE_4__.Slider, {
          value: [target],
          min: lo,
          max: p.price,
          step: 1,
          onValueChange: v => setTarget(v[0]),
          className: "mt-3 [&_[role=slider]]:border-emerald-400 [&_[role=slider]]:bg-white [&>span:first-child>span]:bg-emerald-400 [&>span:first-child]:bg-white/10",
          "data-testid": `tall-alert-slider-${p.id}`,
          "x-file-name": "TallCard",
          "x-line-number": "46",
          "x-column": "10",
          "x-component": "Slider",
          "x-id": "TallCard_46_10",
          "x-dynamic": "true"
        }, void 0, false, {
          fileName: _jsxFileName,
          lineNumber: 46,
          columnNumber: 11
        }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)(framer_motion__WEBPACK_IMPORTED_MODULE_0__.motion.button, {
          whileTap: {
            scale: 0.96
          },
          onClick: () => track({
            id: p.id,
            name: p.name,
            price: p.price,
            image: p.image,
            target,
            store: _data__WEBPACK_IMPORTED_MODULE_5__.STORES[p.stores[0].id].name
          }),
          className: "mt-3.5 flex w-full items-center justify-center gap-2 rounded-full bg-white py-2.5 text-sm font-semibold text-[#0A0B0E] transition-colors hover:bg-emerald-300",
          "data-testid": `tall-alert-btn-${p.id}`,
          "x-file-name": "TallCard",
          "x-line-number": "47",
          "x-column": "10",
          "x-component": "button",
          "x-id": "TallCard_47_10",
          "x-dynamic": "false",
          children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_9__.jsxDEV)(lucide_react__WEBPACK_IMPORTED_MODULE_2__["default"], {
            className: "h-4 w-4",
            "x-file-name": "TallCard",
            "x-line-number": "48",
            "x-column": "12",
            "x-component": "BellRing",
            "x-id": "TallCard_48_12",
            "x-dynamic": "false"
          }, void 0, false, {
            fileName: _jsxFileName,
            lineNumber: 48,
            columnNumber: 13
          }, undefined), " Alert me"]
        }, void 0, true, {
          fileName: _jsxFileName,
          lineNumber: 47,
          columnNumber: 11
        }, undefined)]
      }, void 0, true, {
        fileName: _jsxFileName,
        lineNumber: 41,
        columnNumber: 9
      }, undefined)]
    }, void 0, true, {
      fileName: _jsxFileName,
      lineNumber: 28,
      columnNumber: 7
    }, undefined)]
  }, void 0, true, {
    fileName: _jsxFileName,
    lineNumber: 19,
    columnNumber: 5
  }, undefined);
};
_s(TallCard, "Soc8bZe/Mfjk6fft2uy1ax9MmhM=", false, function () {
  return [_PriceHoundContext__WEBPACK_IMPORTED_MODULE_7__.usePH];
});
_c = TallCard;
var _c;
__webpack_require__.$Refresh$.register(_c, "TallCard");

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
