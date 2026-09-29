components/pricehound/cards/WideCard.jsx"
/*!******************************************************!*\
  !*** ./src/components/pricehound/cards/WideCard.jsx ***!
  \******************************************************/
(module, __webpack_exports__, __webpack_require__) {

"use strict";
__webpack_require__.r(__webpack_exports__);
/* harmony export */ __webpack_require__.d(__webpack_exports__, {
/* harmony export */   WideCard: () => (/* binding */ WideCard)
/* harmony export */ });
/* harmony import */ var framer_motion__WEBPACK_IMPORTED_MODULE_0__ = __webpack_require__(/*! framer-motion */ "./node_modules/framer-motion/dist/es/render/components/motion/proxy.mjs");
/* harmony import */ var lucide_react__WEBPACK_IMPORTED_MODULE_1__ = __webpack_require__(/*! lucide-react */ "./node_modules/lucide-react/dist/esm/icons/arrow-down-right.js");
/* harmony import */ var lucide_react__WEBPACK_IMPORTED_MODULE_2__ = __webpack_require__(/*! lucide-react */ "./node_modules/lucide-react/dist/esm/icons/check.js");
/* harmony import */ var lucide_react__WEBPACK_IMPORTED_MODULE_3__ = __webpack_require__(/*! lucide-react */ "./node_modules/lucide-react/dist/esm/icons/plus.js");
/* harmony import */ var _data__WEBPACK_IMPORTED_MODULE_4__ = __webpack_require__(/*! ../data */ "./src/components/pricehound/data.js");
/* harmony import */ var _atoms__WEBPACK_IMPORTED_MODULE_5__ = __webpack_require__(/*! ../atoms */ "./src/components/pricehound/atoms.jsx");
/* harmony import */ var _PriceHoundContext__WEBPACK_IMPORTED_MODULE_6__ = __webpack_require__(/*! ../PriceHoundContext */ "./src/components/pricehound/PriceHoundContext.jsx");
/* harmony import */ var _CardShell__WEBPACK_IMPORTED_MODULE_7__ = __webpack_require__(/*! ./CardShell */ "./src/components/pricehound/cards/CardShell.jsx");
/* harmony import */ var react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_8__ = __webpack_require__(/*! react/jsx-dev-runtime */ "./node_modules/react/jsx-dev-runtime.js");
/* provided dependency */ var __react_refresh_utils__ = __webpack_require__(/*! ./node_modules/@pmmmwh/react-refresh-webpack-plugin/lib/runtime/RefreshUtils.js */ "./node_modules/@pmmmwh/react-refresh-webpack-plugin/lib/runtime/RefreshUtils.js");
__webpack_require__.$Refresh$.runtime = __webpack_require__(/*! ./node_modules/react-refresh/runtime.js */ "./node_modules/react-refresh/runtime.js");

var _jsxFileName = "/app/frontend/src/components/pricehound/cards/WideCard.jsx",
  _s = __webpack_require__.$Refresh$.signature();







const WideCard = ({
  p
}) => {
  _s();
  const {
    track,
    isTracked
  } = (0,_PriceHoundContext__WEBPACK_IMPORTED_MODULE_6__.usePH)();
  const on = isTracked(p.id);
  const stores = p.stores.slice(0, 3);
  const max = Math.max(...p.stores.map(s => s.price));
  const min = Math.min(...p.stores.map(s => s.price));
  return /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_8__.jsxDEV)(_CardShell__WEBPACK_IMPORTED_MODULE_7__.CardShell, {
    testId: "bento-card-wide-comparison",
    className: "p-4 sm:p-5",
    "x-file-name": "WideCard",
    "x-line-number": "15",
    "x-column": "4",
    "x-component": "CardShell",
    "x-id": "WideCard_15_4",
    "x-dynamic": "true",
    children: /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_8__.jsxDEV)("div", {
      className: "grid h-full gap-5 sm:grid-cols-[0.9fr_1.1fr]",
      "x-file-name": "WideCard",
      "x-line-number": "16",
      "x-column": "6",
      "x-component": "div",
      "x-id": "WideCard_16_6",
      "x-dynamic": "false",
      children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_8__.jsxDEV)(_atoms__WEBPACK_IMPORTED_MODULE_5__.ProductPod, {
        src: p.image,
        alt: p.name,
        className: "aspect-[4/3] sm:aspect-auto",
        imgClassName: "p-5 transition-transform duration-700 group-hover:scale-[1.06]",
        "x-file-name": "WideCard",
        "x-line-number": "17",
        "x-column": "8",
        "x-component": "ProductPod",
        "x-id": "WideCard_17_8",
        "x-dynamic": "true",
        children: /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_8__.jsxDEV)("span", {
          className: "absolute left-3 top-3 rounded-full bg-[#0A0B0E] px-2.5 py-1 text-[10px] font-semibold uppercase tracking-[0.14em] text-white",
          "x-file-name": "WideCard",
          "x-line-number": "18",
          "x-column": "10",
          "x-component": "span",
          "x-id": "WideCard_18_10",
          "x-dynamic": "true",
          "x-source-type": "prop",
          "x-source-var": "p",
          "x-source-path": "category",
          "x-source-editable": "false",
          children: p.category
        }, void 0, false, {
          fileName: _jsxFileName,
          lineNumber: 18,
          columnNumber: 11
        }, undefined)
      }, void 0, false, {
        fileName: _jsxFileName,
        lineNumber: 17,
        columnNumber: 9
      }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_8__.jsxDEV)("div", {
        className: "flex min-w-0 flex-col py-1 pr-1",
        "x-file-name": "WideCard",
        "x-line-number": "20",
        "x-column": "8",
        "x-component": "div",
        "x-id": "WideCard_20_8",
        "x-dynamic": "false",
        children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_8__.jsxDEV)("div", {
          className: "flex items-start justify-between gap-3",
          "x-file-name": "WideCard",
          "x-line-number": "21",
          "x-column": "10",
          "x-component": "div",
          "x-id": "WideCard_21_10",
          "x-dynamic": "false",
          children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_8__.jsxDEV)("div", {
            className: "min-w-0",
            "x-file-name": "WideCard",
            "x-line-number": "22",
            "x-column": "12",
            "x-component": "div",
            "x-id": "WideCard_22_12",
            "x-dynamic": "false",
            children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_8__.jsxDEV)("span", {
              className: "text-[11px] uppercase tracking-[0.18em] text-slate-400",
              "x-file-name": "WideCard",
              "x-line-number": "23",
              "x-column": "14",
              "x-component": "span",
              "x-id": "WideCard_23_14",
              "x-dynamic": "true",
              "x-source-type": "prop",
              "x-source-var": "p",
              "x-source-path": "brand",
              "x-source-editable": "false",
              children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_8__.jsxDEV)("span", {
                "data-ve-dynamic": "true",
                "x-excluded": "true",
                style: {
                  display: "contents"
                },
                "x-file-name": "WideCard",
                "x-line-number": "23",
                "x-column": "14",
                "x-component": "span",
                "x-id": "WideCard_23_14_expr0",
                "x-dynamic": "true",
                "x-source-type": "prop",
                "x-source-var": "p",
                "x-source-path": "brand",
                "x-source-editable": "false",
                children: p.brand
              }, void 0, false), " \xB7 price spread"]
            }, void 0, true, {
              fileName: _jsxFileName,
              lineNumber: 23,
              columnNumber: 15
            }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_8__.jsxDEV)("h3", {
              className: "mt-1 truncate font-display text-xl font-bold tracking-tight text-white sm:text-2xl",
              "x-file-name": "WideCard",
              "x-line-number": "24",
              "x-column": "14",
              "x-component": "h3",
              "x-id": "WideCard_24_14",
              "x-dynamic": "true",
              "x-source-type": "prop",
              "x-source-var": "p",
              "x-source-path": "name",
              "x-source-editable": "false",
              children: p.name
            }, void 0, false, {
              fileName: _jsxFileName,
              lineNumber: 24,
              columnNumber: 15
            }, undefined)]
          }, void 0, true, {
            fileName: _jsxFileName,
            lineNumber: 22,
            columnNumber: 13
          }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_8__.jsxDEV)(framer_motion__WEBPACK_IMPORTED_MODULE_0__.motion.button, {
            whileTap: {
              scale: 0.85
            },
            onClick: () => track({
              id: p.id,
              name: p.name,
              price: p.price,
              image: p.image,
              store: _data__WEBPACK_IMPORTED_MODULE_4__.STORES[p.stores[0].id].name
            }),
            className: `flex h-9 w-9 shrink-0 items-center justify-center rounded-full transition-colors ${on ? "bg-emerald-400 text-[#04140D]" : "bg-white/[0.07] text-white hover:bg-white hover:text-black"}`,
            "data-testid": `wide-track-btn-${p.id}`,
            "aria-label": "Track",
            "x-file-name": "WideCard",
            "x-line-number": "26",
            "x-column": "12",
            "x-component": "button",
            "x-id": "WideCard_26_12",
            "x-dynamic": "true",
            "x-source-type": "computed",
            "x-source-editable": "false",
            children: on ? /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_8__.jsxDEV)(lucide_react__WEBPACK_IMPORTED_MODULE_2__["default"], {
              className: "h-4 w-4",
              strokeWidth: 3
            }, void 0, false, {
              fileName: _jsxFileName,
              lineNumber: 27,
              columnNumber: 21
            }, undefined) : /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_8__.jsxDEV)(lucide_react__WEBPACK_IMPORTED_MODULE_3__["default"], {
              className: "h-4 w-4"
            }, void 0, false, {
              fileName: _jsxFileName,
              lineNumber: 27,
              columnNumber: 69
            }, undefined)
          }, void 0, false, {
            fileName: _jsxFileName,
            lineNumber: 26,
            columnNumber: 13
          }, undefined)]
        }, void 0, true, {
          fileName: _jsxFileName,
          lineNumber: 21,
          columnNumber: 11
        }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_8__.jsxDEV)("div", {
          className: "mt-4 flex flex-col gap-2.5",
          "x-file-name": "WideCard",
          "x-line-number": "30",
          "x-column": "10",
          "x-component": "div",
          "x-id": "WideCard_30_10",
          "x-dynamic": "true",
          "x-source-type": "computed",
          "x-source-editable": "false",
          children: stores.map((s, i) => {
            const best = s.price === min;
            return /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_8__.jsxDEV)("div", {
              className: "flex items-center gap-3",
              "x-file-name": "WideCard",
              "x-line-number": "34",
              "x-column": "16",
              "x-component": "div",
              "x-id": "WideCard_34_16",
              "x-dynamic": "false",
              children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_8__.jsxDEV)(_atoms__WEBPACK_IMPORTED_MODULE_5__.StoreMark, {
                id: s.id,
                size: 24,
                "x-file-name": "WideCard",
                "x-line-number": "35",
                "x-column": "18",
                "x-component": "StoreMark",
                "x-id": "WideCard_35_18",
                "x-dynamic": "true",
                "x-source-type": "external",
                "x-source-var": "stores",
                "x-source-editable": "false",
                "x-array-var": "stores",
                "x-array-item-param": "s"
              }, void 0, false, {
                fileName: _jsxFileName,
                lineNumber: 35,
                columnNumber: 19
              }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_8__.jsxDEV)("div", {
                className: "relative h-7 flex-1 overflow-hidden rounded-full bg-white/[0.04]",
                "x-file-name": "WideCard",
                "x-line-number": "36",
                "x-column": "18",
                "x-component": "div",
                "x-id": "WideCard_36_18",
                "x-dynamic": "false",
                children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_8__.jsxDEV)(framer_motion__WEBPACK_IMPORTED_MODULE_0__.motion.div, {
                  initial: {
                    width: 0
                  },
                  whileInView: {
                    width: `${s.price / max * 100}%`
                  },
                  viewport: {
                    once: true
                  },
                  transition: {
                    duration: 1.1,
                    delay: 0.2 + i * 0.1,
                    ease: [0.22, 1, 0.36, 1]
                  },
                  className: `absolute inset-y-0 left-0 rounded-full ${best ? "bg-emerald-400/25" : "bg-white/[0.07]"}`,
                  "x-file-name": "WideCard",
                  "x-line-number": "37",
                  "x-column": "20",
                  "x-component": "div",
                  "x-id": "WideCard_37_20",
                  "x-dynamic": "false"
                }, void 0, false, {
                  fileName: _jsxFileName,
                  lineNumber: 37,
                  columnNumber: 21
                }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_8__.jsxDEV)("span", {
                  className: "relative flex h-full items-center px-3 text-xs font-medium text-slate-300",
                  "x-file-name": "WideCard",
                  "x-line-number": "38",
                  "x-column": "20",
                  "x-component": "span",
                  "x-id": "WideCard_38_20",
                  "x-dynamic": "true",
                  "x-source-type": "static-imported",
                  "x-source-var": "STORES",
                  "x-source-file": "../data",
                  "x-source-file-abs": "/app/frontend/src/components/pricehound/data.js",
                  "x-source-line": "18",
                  "x-source-path": "name",
                  "x-source-editable": "true",
                  children: _data__WEBPACK_IMPORTED_MODULE_4__.STORES[s.id].name
                }, void 0, false, {
                  fileName: _jsxFileName,
                  lineNumber: 38,
                  columnNumber: 21
                }, undefined)]
              }, void 0, true, {
                fileName: _jsxFileName,
                lineNumber: 36,
                columnNumber: 19
              }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_8__.jsxDEV)(_atoms__WEBPACK_IMPORTED_MODULE_5__.Price, {
                usd: s.price,
                className: `w-20 justify-end text-right font-display text-sm font-bold ${best ? "text-emerald-300" : "text-white"}`,
                "x-file-name": "WideCard",
                "x-line-number": "40",
                "x-column": "18",
                "x-component": "Price",
                "x-id": "WideCard_40_18",
                "x-dynamic": "true",
                "x-source-type": "external",
                "x-source-var": "stores",
                "x-source-editable": "false",
                "x-array-var": "stores",
                "x-array-item-param": "s"
              }, void 0, false, {
                fileName: _jsxFileName,
                lineNumber: 40,
                columnNumber: 19
              }, undefined)]
            }, s.id, true, {
              fileName: _jsxFileName,
              lineNumber: 34,
              columnNumber: 17
            }, undefined);
          })
        }, void 0, false, {
          fileName: _jsxFileName,
          lineNumber: 30,
          columnNumber: 11
        }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_8__.jsxDEV)("div", {
          className: "mt-auto flex items-end justify-between gap-3 pt-4",
          "x-file-name": "WideCard",
          "x-line-number": "45",
          "x-column": "10",
          "x-component": "div",
          "x-id": "WideCard_45_10",
          "x-dynamic": "false",
          children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_8__.jsxDEV)("div", {
            "x-file-name": "WideCard",
            "x-line-number": "46",
            "x-column": "12",
            "x-component": "div",
            "x-id": "WideCard_46_12",
            "x-dynamic": "false",
            children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_8__.jsxDEV)("span", {
              className: "text-[11px] uppercase tracking-[0.16em] text-slate-500",
              "x-file-name": "WideCard",
              "x-line-number": "47",
              "x-column": "14",
              "x-component": "span",
              "x-id": "WideCard_47_14",
              "x-dynamic": "false",
              children: "Arbitrage margin"
            }, void 0, false, {
              fileName: _jsxFileName,
              lineNumber: 47,
              columnNumber: 15
            }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_8__.jsxDEV)("div", {
              className: "mt-1 flex items-center gap-1.5 font-display text-2xl font-extrabold tracking-tight text-emerald-300 sm:text-3xl",
              "data-testid": `wide-save-${p.id}`,
              "x-file-name": "WideCard",
              "x-line-number": "48",
              "x-column": "14",
              "x-component": "div",
              "x-id": "WideCard_48_14",
              "x-dynamic": "false",
              children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_8__.jsxDEV)(lucide_react__WEBPACK_IMPORTED_MODULE_1__["default"], {
                className: "h-6 w-6",
                strokeWidth: 2.5,
                "x-file-name": "WideCard",
                "x-line-number": "49",
                "x-column": "16",
                "x-component": "ArrowDownRight",
                "x-id": "WideCard_49_16",
                "x-dynamic": "false"
              }, void 0, false, {
                fileName: _jsxFileName,
                lineNumber: 49,
                columnNumber: 17
              }, undefined), " Save ", /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_8__.jsxDEV)(_atoms__WEBPACK_IMPORTED_MODULE_5__.Price, {
                usd: max - min,
                "x-file-name": "WideCard",
                "x-line-number": "49",
                "x-column": "78",
                "x-component": "Price",
                "x-id": "WideCard_49_78",
                "x-dynamic": "true"
              }, void 0, false, {
                fileName: _jsxFileName,
                lineNumber: 49,
                columnNumber: 79
              }, undefined)]
            }, void 0, true, {
              fileName: _jsxFileName,
              lineNumber: 48,
              columnNumber: 15
            }, undefined)]
          }, void 0, true, {
            fileName: _jsxFileName,
            lineNumber: 46,
            columnNumber: 13
          }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_8__.jsxDEV)("span", {
            className: "rounded-full bg-white/[0.06] px-3 py-1.5 text-xs text-slate-300",
            "x-file-name": "WideCard",
            "x-line-number": "52",
            "x-column": "12",
            "x-component": "span",
            "x-id": "WideCard_52_12",
            "x-dynamic": "true",
            "x-source-type": "static-imported",
            "x-source-var": "STORES",
            "x-source-file": "../data",
            "x-source-file-abs": "/app/frontend/src/components/pricehound/data.js",
            "x-source-line": "18",
            "x-source-path": "name",
            "x-source-editable": "true",
            children: ["best at ", /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_8__.jsxDEV)("span", {
              "data-ve-dynamic": "true",
              "x-excluded": "true",
              style: {
                display: "contents"
              },
              "x-file-name": "WideCard",
              "x-line-number": "52",
              "x-column": "12",
              "x-component": "span",
              "x-id": "WideCard_52_12_expr1",
              "x-dynamic": "true",
              "x-source-type": "static-imported",
              "x-source-var": "STORES",
              "x-source-file": "../data",
              "x-source-file-abs": "/app/frontend/src/components/pricehound/data.js",
              "x-source-line": "18",
              "x-source-path": "name",
              "x-source-editable": "true",
              children: _data__WEBPACK_IMPORTED_MODULE_4__.STORES[p.stores[0].id].name
            }, void 0, false)]
          }, void 0, true, {
            fileName: _jsxFileName,
            lineNumber: 52,
            columnNumber: 13
          }, undefined)]
        }, void 0, true, {
          fileName: _jsxFileName,
          lineNumber: 45,
          columnNumber: 11
        }, undefined)]
      }, void 0, true, {
        fileName: _jsxFileName,
        lineNumber: 20,
        columnNumber: 9
      }, undefined)]
    }, void 0, true, {
      fileName: _jsxFileName,
      lineNumber: 16,
      columnNumber: 7
    }, undefined)
  }, void 0, false, {
    fileName: _jsxFileName,
    lineNumber: 15,
    columnNumber: 5
  }, undefined);
};
_s(WideCard, "AzlTjAbDn2c5VYFBojwwurvlk6E=", false, function () {
  return [_PriceHoundContext__WEBPACK_IMPORTED_MODULE_6__.usePH];
});
_c = WideCard;
var _c;
__webpack_require__.$Refresh$.register(_c, "WideCard");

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
