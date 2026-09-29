components/pricehound/StoreChips.jsx"
/*!**************************************************!*\
  !*** ./src/components/pricehound/StoreChips.jsx ***!
  \**************************************************/
(module, __webpack_exports__, __webpack_require__) {

"use strict";
__webpack_require__.r(__webpack_exports__);
/* harmony export */ __webpack_require__.d(__webpack_exports__, {
/* harmony export */   StoreChips: () => (/* binding */ StoreChips)
/* harmony export */ });
/* harmony import */ var framer_motion__WEBPACK_IMPORTED_MODULE_0__ = __webpack_require__(/*! framer-motion */ "./node_modules/framer-motion/dist/es/components/AnimatePresence/index.mjs");
/* harmony import */ var framer_motion__WEBPACK_IMPORTED_MODULE_1__ = __webpack_require__(/*! framer-motion */ "./node_modules/framer-motion/dist/es/render/components/motion/proxy.mjs");
/* harmony import */ var lucide_react__WEBPACK_IMPORTED_MODULE_2__ = __webpack_require__(/*! lucide-react */ "./node_modules/lucide-react/dist/esm/icons/arrow-up-right.js");
/* harmony import */ var lucide_react__WEBPACK_IMPORTED_MODULE_3__ = __webpack_require__(/*! lucide-react */ "./node_modules/lucide-react/dist/esm/icons/crown.js");
/* harmony import */ var react__WEBPACK_IMPORTED_MODULE_4__ = __webpack_require__(/*! react */ "./node_modules/react/index.js");
/* harmony import */ var react__WEBPACK_IMPORTED_MODULE_4___default = /*#__PURE__*/__webpack_require__.n(react__WEBPACK_IMPORTED_MODULE_4__);
/* harmony import */ var _data__WEBPACK_IMPORTED_MODULE_5__ = __webpack_require__(/*! ./data */ "./src/components/pricehound/data.js");
/* harmony import */ var _atoms__WEBPACK_IMPORTED_MODULE_6__ = __webpack_require__(/*! ./atoms */ "./src/components/pricehound/atoms.jsx");
/* harmony import */ var react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__ = __webpack_require__(/*! react/jsx-dev-runtime */ "./node_modules/react/jsx-dev-runtime.js");
/* provided dependency */ var __react_refresh_utils__ = __webpack_require__(/*! ./node_modules/@pmmmwh/react-refresh-webpack-plugin/lib/runtime/RefreshUtils.js */ "./node_modules/@pmmmwh/react-refresh-webpack-plugin/lib/runtime/RefreshUtils.js");
__webpack_require__.$Refresh$.runtime = __webpack_require__(/*! ./node_modules/react-refresh/runtime.js */ "./node_modules/react-refresh/runtime.js");

var _jsxFileName = "/app/frontend/src/components/pricehound/StoreChips.jsx",
  _s = __webpack_require__.$Refresh$.signature();






const StoreChips = ({
  stores
}) => {
  _s();
  const [open, setOpen] = (0,react__WEBPACK_IMPORTED_MODULE_4__.useState)(null);
  const best = Math.min(...stores.map(s => s.price));
  return /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)("div", {
    "x-file-name": "StoreChips",
    "x-line-number": "11",
    "x-column": "4",
    "x-component": "div",
    "x-id": "StoreChips_11_4",
    "x-dynamic": "false",
    children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)("span", {
      className: "text-[11px] uppercase tracking-[0.18em] text-slate-400",
      "x-file-name": "StoreChips",
      "x-line-number": "12",
      "x-column": "6",
      "x-component": "span",
      "x-id": "StoreChips_12_6",
      "x-dynamic": "false",
      children: "Compare stores \xB7 tap to expand"
    }, void 0, false, {
      fileName: _jsxFileName,
      lineNumber: 12,
      columnNumber: 7
    }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)("div", {
      className: "mt-3 flex flex-col gap-2",
      "x-file-name": "StoreChips",
      "x-line-number": "13",
      "x-column": "6",
      "x-component": "div",
      "x-id": "StoreChips_13_6",
      "x-dynamic": "true",
      "x-source-type": "computed",
      "x-source-editable": "false",
      children: stores.map(s => {
        const isOpen = open === s.id;
        const isBest = s.price === best;
        return /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)(framer_motion__WEBPACK_IMPORTED_MODULE_1__.motion.button, {
          layout: true,
          onClick: () => setOpen(isOpen ? null : s.id),
          transition: {
            layout: {
              type: "spring",
              stiffness: 380,
              damping: 32
            }
          },
          className: `overflow-hidden rounded-2xl border text-left transition-colors duration-300 ${isBest ? "border-emerald-400/40 bg-emerald-400/[0.08]" : "border-white/10 bg-white/[0.03] hover:border-white/25"}`,
          "data-testid": `hero-store-chip-${s.id}`,
          "x-file-name": "StoreChips",
          "x-line-number": "18",
          "x-column": "12",
          "x-component": "button",
          "x-id": "StoreChips_18_12",
          "x-dynamic": "false",
          children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)(framer_motion__WEBPACK_IMPORTED_MODULE_1__.motion.div, {
            layout: "position",
            className: "flex items-center gap-3 px-3.5 py-2.5",
            "x-file-name": "StoreChips",
            "x-line-number": "26",
            "x-column": "14",
            "x-component": "div",
            "x-id": "StoreChips_26_14",
            "x-dynamic": "true",
            "x-source-type": "computed",
            "x-source-editable": "false",
            children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)(_atoms__WEBPACK_IMPORTED_MODULE_6__.StoreMark, {
              id: s.id,
              "x-file-name": "StoreChips",
              "x-line-number": "27",
              "x-column": "16",
              "x-component": "StoreMark",
              "x-id": "StoreChips_27_16",
              "x-dynamic": "true",
              "x-source-type": "external",
              "x-source-var": "stores",
              "x-source-file": "./data",
              "x-source-file-abs": "/app/frontend/src/components/pricehound/data.js",
              "x-source-line": "62",
              "x-source-editable": "false",
              "x-array-var": "stores",
              "x-array-file": "./data",
              "x-array-line": "62",
              "x-array-item-param": "s"
            }, void 0, false, {
              fileName: _jsxFileName,
              lineNumber: 27,
              columnNumber: 17
            }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)("span", {
              className: "flex-1 text-sm font-medium text-white",
              "x-file-name": "StoreChips",
              "x-line-number": "28",
              "x-column": "16",
              "x-component": "span",
              "x-id": "StoreChips_28_16",
              "x-dynamic": "true",
              "x-source-type": "static-imported",
              "x-source-var": "STORES",
              "x-source-file": "./data",
              "x-source-file-abs": "/app/frontend/src/components/pricehound/data.js",
              "x-source-line": "18",
              "x-source-path": "name",
              "x-source-editable": "true",
              children: _data__WEBPACK_IMPORTED_MODULE_5__.STORES[s.id].name
            }, void 0, false, {
              fileName: _jsxFileName,
              lineNumber: 28,
              columnNumber: 17
            }, undefined), isBest && /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)(lucide_react__WEBPACK_IMPORTED_MODULE_3__["default"], {
              className: "h-3.5 w-3.5 text-emerald-300",
              "x-file-name": "StoreChips",
              "x-line-number": "29",
              "x-column": "27",
              "x-component": "Crown",
              "x-id": "StoreChips_29_27",
              "x-dynamic": "true",
              "x-source-type": "external",
              "x-source-var": "stores",
              "x-source-file": "./data",
              "x-source-file-abs": "/app/frontend/src/components/pricehound/data.js",
              "x-source-line": "62",
              "x-source-editable": "false",
              "x-array-var": "stores",
              "x-array-file": "./data",
              "x-array-line": "62",
              "x-array-item-param": "s"
            }, void 0, false, {
              fileName: _jsxFileName,
              lineNumber: 29,
              columnNumber: 28
            }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)(_atoms__WEBPACK_IMPORTED_MODULE_6__.Price, {
              usd: s.price,
              className: `font-display text-sm font-bold ${isBest ? "text-emerald-300" : "text-white"}`,
              "x-file-name": "StoreChips",
              "x-line-number": "30",
              "x-column": "16",
              "x-component": "Price",
              "x-id": "StoreChips_30_16",
              "x-dynamic": "true",
              "x-source-type": "external",
              "x-source-var": "stores",
              "x-source-file": "./data",
              "x-source-file-abs": "/app/frontend/src/components/pricehound/data.js",
              "x-source-line": "62",
              "x-source-editable": "false",
              "x-array-var": "stores",
              "x-array-file": "./data",
              "x-array-line": "62",
              "x-array-item-param": "s"
            }, void 0, false, {
              fileName: _jsxFileName,
              lineNumber: 30,
              columnNumber: 17
            }, undefined)]
          }, void 0, true, {
            fileName: _jsxFileName,
            lineNumber: 26,
            columnNumber: 15
          }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)(framer_motion__WEBPACK_IMPORTED_MODULE_0__.AnimatePresence, {
            initial: false,
            "x-file-name": "StoreChips",
            "x-line-number": "32",
            "x-column": "14",
            "x-component": "AnimatePresence",
            "x-id": "StoreChips_32_14",
            "x-dynamic": "true",
            "x-source-type": "computed",
            "x-source-editable": "false",
            children: isOpen && /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)(framer_motion__WEBPACK_IMPORTED_MODULE_1__.motion.div, {
              initial: {
                opacity: 0,
                height: 0
              },
              animate: {
                opacity: 1,
                height: "auto"
              },
              exit: {
                opacity: 0,
                height: 0
              },
              transition: {
                duration: 0.35
              },
              className: "px-3.5",
              "data-testid": `hero-store-detail-${s.id}`,
              "x-file-name": "StoreChips",
              "x-line-number": "34",
              "x-column": "18",
              "x-component": "div",
              "x-id": "StoreChips_34_18",
              "x-dynamic": "true",
              "x-source-type": "computed",
              "x-source-editable": "false",
              children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)("div", {
                className: "flex items-center justify-between border-t border-white/[0.07] py-2.5 text-xs text-slate-400",
                "x-file-name": "StoreChips",
                "x-line-number": "35",
                "x-column": "20",
                "x-component": "div",
                "x-id": "StoreChips_35_20",
                "x-dynamic": "false",
                children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)("span", {
                  "x-file-name": "StoreChips",
                  "x-line-number": "36",
                  "x-column": "22",
                  "x-component": "span",
                  "x-id": "StoreChips_36_22",
                  "x-dynamic": "true",
                  "x-source-type": "static-imported",
                  "x-source-var": "stores",
                  "x-source-file": "./data",
                  "x-source-file-abs": "/app/frontend/src/components/pricehound/data.js",
                  "x-source-line": "62",
                  "x-source-path": "ship",
                  "x-source-editable": "false",
                  "x-array-var": "stores",
                  "x-array-file": "./data",
                  "x-array-line": "62",
                  "x-array-item-param": "s",
                  children: s.ship
                }, void 0, false, {
                  fileName: _jsxFileName,
                  lineNumber: 36,
                  columnNumber: 23
                }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)("span", {
                  "x-file-name": "StoreChips",
                  "x-line-number": "37",
                  "x-column": "22",
                  "x-component": "span",
                  "x-id": "StoreChips_37_22",
                  "x-dynamic": "true",
                  "x-source-type": "static-imported",
                  "x-source-var": "stores",
                  "x-source-file": "./data",
                  "x-source-file-abs": "/app/frontend/src/components/pricehound/data.js",
                  "x-source-line": "62",
                  "x-source-path": "stock",
                  "x-source-editable": "false",
                  "x-array-var": "stores",
                  "x-array-file": "./data",
                  "x-array-line": "62",
                  "x-array-item-param": "s",
                  children: s.stock
                }, void 0, false, {
                  fileName: _jsxFileName,
                  lineNumber: 37,
                  columnNumber: 23
                }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)("span", {
                  className: "flex items-center gap-1 font-semibold text-white",
                  "x-file-name": "StoreChips",
                  "x-line-number": "38",
                  "x-column": "22",
                  "x-component": "span",
                  "x-id": "StoreChips_38_22",
                  "x-dynamic": "false",
                  children: ["Visit ", /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)(lucide_react__WEBPACK_IMPORTED_MODULE_2__["default"], {
                    className: "h-3.5 w-3.5",
                    "x-file-name": "StoreChips",
                    "x-line-number": "38",
                    "x-column": "95",
                    "x-component": "ArrowUpRight",
                    "x-id": "StoreChips_38_95",
                    "x-dynamic": "true",
                    "x-source-type": "external",
                    "x-source-var": "stores",
                    "x-source-file": "./data",
                    "x-source-file-abs": "/app/frontend/src/components/pricehound/data.js",
                    "x-source-line": "62",
                    "x-source-editable": "false",
                    "x-array-var": "stores",
                    "x-array-file": "./data",
                    "x-array-line": "62",
                    "x-array-item-param": "s"
                  }, void 0, false, {
                    fileName: _jsxFileName,
                    lineNumber: 38,
                    columnNumber: 96
                  }, undefined)]
                }, void 0, true, {
                  fileName: _jsxFileName,
                  lineNumber: 38,
                  columnNumber: 23
                }, undefined)]
              }, void 0, true, {
                fileName: _jsxFileName,
                lineNumber: 35,
                columnNumber: 21
              }, undefined), !isBest && /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)("div", {
                className: "pb-2.5 text-xs text-amber-300",
                "x-file-name": "StoreChips",
                "x-line-number": "41",
                "x-column": "22",
                "x-component": "div",
                "x-id": "StoreChips_41_22",
                "x-dynamic": "false",
                children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)(_atoms__WEBPACK_IMPORTED_MODULE_6__.Price, {
                  usd: s.price - best,
                  "x-file-name": "StoreChips",
                  "x-line-number": "42",
                  "x-column": "24",
                  "x-component": "Price",
                  "x-id": "StoreChips_42_24",
                  "x-dynamic": "true",
                  "x-source-type": "external",
                  "x-source-var": "stores",
                  "x-source-file": "./data",
                  "x-source-file-abs": "/app/frontend/src/components/pricehound/data.js",
                  "x-source-line": "62",
                  "x-source-editable": "false",
                  "x-array-var": "stores",
                  "x-array-file": "./data",
                  "x-array-line": "62",
                  "x-array-item-param": "s"
                }, void 0, false, {
                  fileName: _jsxFileName,
                  lineNumber: 42,
                  columnNumber: 25
                }, undefined), " more than the best price"]
              }, void 0, true, {
                fileName: _jsxFileName,
                lineNumber: 41,
                columnNumber: 23
              }, undefined)]
            }, void 0, true, {
              fileName: _jsxFileName,
              lineNumber: 34,
              columnNumber: 19
            }, undefined)
          }, void 0, false, {
            fileName: _jsxFileName,
            lineNumber: 32,
            columnNumber: 15
          }, undefined)]
        }, s.id, true, {
          fileName: _jsxFileName,
          lineNumber: 18,
          columnNumber: 13
        }, undefined);
      })
    }, void 0, false, {
      fileName: _jsxFileName,
      lineNumber: 13,
      columnNumber: 7
    }, undefined)]
  }, void 0, true, {
    fileName: _jsxFileName,
    lineNumber: 11,
    columnNumber: 5
  }, undefined);
};
_s(StoreChips, "3gHT60S3lHEhyYybFcB05ha95j4=");
_c = StoreChips;
var _c;
__webpack_require__.$Refresh$.register(_c, "StoreChips");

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
