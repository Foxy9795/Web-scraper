components/pricehound/CurrencySelect.jsx"
/*!******************************************************!*\
  !*** ./src/components/pricehound/CurrencySelect.jsx ***!
  \******************************************************/
(module, __webpack_exports__, __webpack_require__) {

"use strict";
__webpack_require__.r(__webpack_exports__);
/* harmony export */ __webpack_require__.d(__webpack_exports__, {
/* harmony export */   CurrencySelect: () => (/* binding */ CurrencySelect)
/* harmony export */ });
/* harmony import */ var lucide_react__WEBPACK_IMPORTED_MODULE_0__ = __webpack_require__(/*! lucide-react */ "./node_modules/lucide-react/dist/esm/icons/check.js");
/* harmony import */ var lucide_react__WEBPACK_IMPORTED_MODULE_1__ = __webpack_require__(/*! lucide-react */ "./node_modules/lucide-react/dist/esm/icons/chevron-down.js");
/* harmony import */ var _ui_dropdown_menu__WEBPACK_IMPORTED_MODULE_2__ = __webpack_require__(/*! ../ui/dropdown-menu */ "./src/components/ui/dropdown-menu.jsx");
/* harmony import */ var _data__WEBPACK_IMPORTED_MODULE_3__ = __webpack_require__(/*! ./data */ "./src/components/pricehound/data.js");
/* harmony import */ var _PriceHoundContext__WEBPACK_IMPORTED_MODULE_4__ = __webpack_require__(/*! ./PriceHoundContext */ "./src/components/pricehound/PriceHoundContext.jsx");
/* harmony import */ var react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_5__ = __webpack_require__(/*! react/jsx-dev-runtime */ "./node_modules/react/jsx-dev-runtime.js");
/* provided dependency */ var __react_refresh_utils__ = __webpack_require__(/*! ./node_modules/@pmmmwh/react-refresh-webpack-plugin/lib/runtime/RefreshUtils.js */ "./node_modules/@pmmmwh/react-refresh-webpack-plugin/lib/runtime/RefreshUtils.js");
__webpack_require__.$Refresh$.runtime = __webpack_require__(/*! ./node_modules/react-refresh/runtime.js */ "./node_modules/react-refresh/runtime.js");

var _jsxFileName = "/app/frontend/src/components/pricehound/CurrencySelect.jsx",
  _s = __webpack_require__.$Refresh$.signature();





const CurrencySelect = () => {
  _s();
  const {
    currency,
    setCurrency
  } = (0,_PriceHoundContext__WEBPACK_IMPORTED_MODULE_4__.usePH)();
  const cur = _data__WEBPACK_IMPORTED_MODULE_3__.CURRENCIES.find(c => c.code === currency);
  return /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_5__.jsxDEV)(_ui_dropdown_menu__WEBPACK_IMPORTED_MODULE_2__.DropdownMenu, {
    modal: false,
    children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_5__.jsxDEV)(_ui_dropdown_menu__WEBPACK_IMPORTED_MODULE_2__.DropdownMenuTrigger, {
      className: "flex items-center gap-2 rounded-full border border-white/10 bg-white/[0.04] px-3.5 py-2 text-sm font-medium text-white outline-none transition-colors duration-300 hover:border-white/25 hover:bg-white/[0.08] data-[state=open]:border-emerald-400/50",
      "data-testid": "nav-currency-select",
      children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_5__.jsxDEV)("span", {
        className: "flex h-5 w-5 items-center justify-center rounded-full bg-emerald-400/15 text-[11px] font-bold text-emerald-300",
        "x-file-name": "CurrencySelect",
        "x-line-number": "15",
        "x-column": "8",
        "x-component": "span",
        "x-id": "CurrencySelect_15_8",
        "x-dynamic": "true",
        "x-source-type": "unknown",
        "x-source-var": "cur",
        "x-source-path": "symbol",
        "x-source-editable": "false",
        children: cur.symbol
      }, void 0, false, {
        fileName: _jsxFileName,
        lineNumber: 15,
        columnNumber: 9
      }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_5__.jsxDEV)("span", {
        "data-testid": "nav-currency-current",
        "x-file-name": "CurrencySelect",
        "x-line-number": "16",
        "x-column": "8",
        "x-component": "span",
        "x-id": "CurrencySelect_16_8",
        "x-dynamic": "true",
        "x-source-type": "unknown",
        "x-source-var": "currency",
        "x-source-editable": "false",
        children: currency
      }, void 0, false, {
        fileName: _jsxFileName,
        lineNumber: 16,
        columnNumber: 9
      }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_5__.jsxDEV)(lucide_react__WEBPACK_IMPORTED_MODULE_1__["default"], {
        className: "h-3.5 w-3.5 text-slate-400"
      }, void 0, false, {
        fileName: _jsxFileName,
        lineNumber: 17,
        columnNumber: 9
      }, undefined)]
    }, void 0, true, {
      fileName: _jsxFileName,
      lineNumber: 11,
      columnNumber: 7
    }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_5__.jsxDEV)(_ui_dropdown_menu__WEBPACK_IMPORTED_MODULE_2__.DropdownMenuContent, {
      align: "end",
      sideOffset: 10,
      className: "w-52 rounded-2xl border-white/10 bg-[#121318]/95 p-1.5 text-white backdrop-blur-xl",
      children: _data__WEBPACK_IMPORTED_MODULE_3__.CURRENCIES.map(c => /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_5__.jsxDEV)(_ui_dropdown_menu__WEBPACK_IMPORTED_MODULE_2__.DropdownMenuItem, {
        onSelect: () => setCurrency(c.code),
        className: "flex cursor-pointer items-center gap-3 rounded-xl px-3 py-2.5 text-sm focus:bg-white/[0.07] focus:text-white",
        "data-testid": `currency-option-${c.code.toLowerCase()}`,
        "x-file-name": "CurrencySelect",
        "x-line-number": "21",
        "x-column": "10",
        "x-component": "DropdownMenuItem",
        "x-id": "CurrencySelect_21_10",
        "x-dynamic": "true",
        "x-source-type": "computed",
        "x-source-editable": "false",
        children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_5__.jsxDEV)("span", {
          className: "flex h-7 w-7 items-center justify-center rounded-full bg-white/[0.06] text-xs font-bold",
          "x-file-name": "CurrencySelect",
          "x-line-number": "27",
          "x-column": "12",
          "x-component": "span",
          "x-id": "CurrencySelect_27_12",
          "x-dynamic": "true",
          "x-source-type": "static-imported",
          "x-source-var": "CURRENCIES",
          "x-source-file": "./data",
          "x-source-file-abs": "/app/frontend/src/components/pricehound/data.js",
          "x-source-line": "29",
          "x-source-path": "symbol",
          "x-source-editable": "true",
          "x-array-var": "CURRENCIES",
          "x-array-file": "./data",
          "x-array-line": "29",
          "x-array-item-param": "c",
          children: c.symbol
        }, void 0, false, {
          fileName: _jsxFileName,
          lineNumber: 27,
          columnNumber: 13
        }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_5__.jsxDEV)("span", {
          className: "flex-1",
          "x-file-name": "CurrencySelect",
          "x-line-number": "28",
          "x-column": "12",
          "x-component": "span",
          "x-id": "CurrencySelect_28_12",
          "x-dynamic": "false",
          children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_5__.jsxDEV)("span", {
            className: "block font-semibold",
            "x-file-name": "CurrencySelect",
            "x-line-number": "29",
            "x-column": "14",
            "x-component": "span",
            "x-id": "CurrencySelect_29_14",
            "x-dynamic": "true",
            "x-source-type": "static-imported",
            "x-source-var": "CURRENCIES",
            "x-source-file": "./data",
            "x-source-file-abs": "/app/frontend/src/components/pricehound/data.js",
            "x-source-line": "29",
            "x-source-path": "code",
            "x-source-editable": "true",
            "x-array-var": "CURRENCIES",
            "x-array-file": "./data",
            "x-array-line": "29",
            "x-array-item-param": "c",
            children: c.code
          }, void 0, false, {
            fileName: _jsxFileName,
            lineNumber: 29,
            columnNumber: 15
          }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_5__.jsxDEV)("span", {
            className: "block text-xs text-slate-400",
            "x-file-name": "CurrencySelect",
            "x-line-number": "30",
            "x-column": "14",
            "x-component": "span",
            "x-id": "CurrencySelect_30_14",
            "x-dynamic": "true",
            "x-source-type": "static-imported",
            "x-source-var": "CURRENCIES",
            "x-source-file": "./data",
            "x-source-file-abs": "/app/frontend/src/components/pricehound/data.js",
            "x-source-line": "29",
            "x-source-path": "label",
            "x-source-editable": "true",
            "x-array-var": "CURRENCIES",
            "x-array-file": "./data",
            "x-array-line": "29",
            "x-array-item-param": "c",
            children: c.label
          }, void 0, false, {
            fileName: _jsxFileName,
            lineNumber: 30,
            columnNumber: 15
          }, undefined)]
        }, void 0, true, {
          fileName: _jsxFileName,
          lineNumber: 28,
          columnNumber: 13
        }, undefined), c.code === currency && /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_5__.jsxDEV)(lucide_react__WEBPACK_IMPORTED_MODULE_0__["default"], {
          className: "h-4 w-4 text-emerald-400"
        }, void 0, false, {
          fileName: _jsxFileName,
          lineNumber: 32,
          columnNumber: 37
        }, undefined)]
      }, c.code, true, {
        fileName: _jsxFileName,
        lineNumber: 21,
        columnNumber: 11
      }, undefined))
    }, void 0, false, {
      fileName: _jsxFileName,
      lineNumber: 19,
      columnNumber: 7
    }, undefined)]
  }, void 0, true, {
    fileName: _jsxFileName,
    lineNumber: 10,
    columnNumber: 5
  }, undefined);
};
_s(CurrencySelect, "O8QgPege13Duzn4CqlEi99BdQ4A=", false, function () {
  return [_PriceHoundContext__WEBPACK_IMPORTED_MODULE_4__.usePH];
});
_c = CurrencySelect;
var _c;
__webpack_require__.$Refresh$.register(_c, "CurrencySelect");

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
