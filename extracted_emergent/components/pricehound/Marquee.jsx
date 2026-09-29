components/pricehound/Marquee.jsx"
/*!***********************************************!*\
  !*** ./src/components/pricehound/Marquee.jsx ***!
  \***********************************************/
(module, __webpack_exports__, __webpack_require__) {

"use strict";
__webpack_require__.r(__webpack_exports__);
/* harmony export */ __webpack_require__.d(__webpack_exports__, {
/* harmony export */   Marquee: () => (/* binding */ Marquee)
/* harmony export */ });
/* harmony import */ var _data__WEBPACK_IMPORTED_MODULE_0__ = __webpack_require__(/*! ./data */ "./src/components/pricehound/data.js");
/* harmony import */ var react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_1__ = __webpack_require__(/*! react/jsx-dev-runtime */ "./node_modules/react/jsx-dev-runtime.js");
/* provided dependency */ var __react_refresh_utils__ = __webpack_require__(/*! ./node_modules/@pmmmwh/react-refresh-webpack-plugin/lib/runtime/RefreshUtils.js */ "./node_modules/@pmmmwh/react-refresh-webpack-plugin/lib/runtime/RefreshUtils.js");
__webpack_require__.$Refresh$.runtime = __webpack_require__(/*! ./node_modules/react-refresh/runtime.js */ "./node_modules/react-refresh/runtime.js");

var _jsxFileName = "/app/frontend/src/components/pricehound/Marquee.jsx";


const Row = ({
  hidden
}) => /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_1__.jsxDEV)("div", {
  className: "flex shrink-0 items-center gap-10 pr-10",
  "aria-hidden": hidden,
  "x-file-name": "Marquee",
  "x-line-number": "4",
  "x-column": "2",
  "x-component": "div",
  "x-id": "Marquee_4_2",
  "x-dynamic": "true",
  "x-source-type": "computed",
  "x-source-editable": "false",
  children: _data__WEBPACK_IMPORTED_MODULE_0__.MARQUEE_ITEMS.map((t, i) => /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_1__.jsxDEV)("span", {
    className: "flex items-center gap-10",
    "x-file-name": "Marquee",
    "x-line-number": "6",
    "x-column": "6",
    "x-component": "span",
    "x-id": "Marquee_6_6",
    "x-dynamic": "false",
    children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_1__.jsxDEV)("span", {
      className: i % 2 ? "font-display font-extrabold text-emerald-300" : "font-serif italic text-white/90",
      "x-file-name": "Marquee",
      "x-line-number": "7",
      "x-column": "8",
      "x-component": "span",
      "x-id": "Marquee_7_8",
      "x-dynamic": "true",
      "x-source-type": "static-imported",
      "x-source-var": "MARQUEE_ITEMS",
      "x-source-file": "./data",
      "x-source-file-abs": "/app/frontend/src/components/pricehound/data.js",
      "x-source-line": "142",
      "x-source-editable": "true",
      "x-array-var": "MARQUEE_ITEMS",
      "x-array-file": "./data",
      "x-array-line": "142",
      "x-array-item-param": "t",
      children: t
    }, void 0, false, {
      fileName: _jsxFileName,
      lineNumber: 7,
      columnNumber: 9
    }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_1__.jsxDEV)("svg", {
      width: "22",
      height: "22",
      viewBox: "0 0 24 24",
      className: "text-white/25",
      "x-file-name": "Marquee",
      "x-line-number": "8",
      "x-column": "8",
      "x-component": "svg",
      "x-id": "Marquee_8_8",
      "x-dynamic": "false",
      children: /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_1__.jsxDEV)("path", {
        d: "M12 0l2.5 9.5L24 12l-9.5 2.5L12 24l-2.5-9.5L0 12l9.5-2.5z",
        fill: "currentColor",
        "x-file-name": "Marquee",
        "x-line-number": "8",
        "x-column": "82",
        "x-component": "path",
        "x-id": "Marquee_8_82",
        "x-dynamic": "false"
      }, void 0, false, {
        fileName: _jsxFileName,
        lineNumber: 8,
        columnNumber: 83
      }, undefined)
    }, void 0, false, {
      fileName: _jsxFileName,
      lineNumber: 8,
      columnNumber: 9
    }, undefined)]
  }, i, true, {
    fileName: _jsxFileName,
    lineNumber: 6,
    columnNumber: 7
  }, undefined))
}, void 0, false, {
  fileName: _jsxFileName,
  lineNumber: 4,
  columnNumber: 3
}, undefined);
_c = Row;
const Marquee = () => /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_1__.jsxDEV)("section", {
  className: "relative mt-28 overflow-hidden border-y border-white/[0.07] py-7 sm:mt-36",
  "data-testid": "editorial-marquee",
  "x-file-name": "Marquee",
  "x-line-number": "15",
  "x-column": "2",
  "x-component": "section",
  "x-id": "Marquee_15_2",
  "x-dynamic": "false",
  children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_1__.jsxDEV)("div", {
    className: "ph-marquee flex w-max text-4xl tracking-tight sm:text-6xl",
    "x-file-name": "Marquee",
    "x-line-number": "16",
    "x-column": "4",
    "x-component": "div",
    "x-id": "Marquee_16_4",
    "x-dynamic": "false",
    children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_1__.jsxDEV)(Row, {
      "x-file-name": "Marquee",
      "x-line-number": "17",
      "x-column": "6",
      "x-component": "Row",
      "x-id": "Marquee_17_6",
      "x-dynamic": "false"
    }, void 0, false, {
      fileName: _jsxFileName,
      lineNumber: 17,
      columnNumber: 7
    }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_1__.jsxDEV)(Row, {
      hidden: true,
      "x-file-name": "Marquee",
      "x-line-number": "18",
      "x-column": "6",
      "x-component": "Row",
      "x-id": "Marquee_18_6",
      "x-dynamic": "false"
    }, void 0, false, {
      fileName: _jsxFileName,
      lineNumber: 18,
      columnNumber: 7
    }, undefined)]
  }, void 0, true, {
    fileName: _jsxFileName,
    lineNumber: 16,
    columnNumber: 5
  }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_1__.jsxDEV)("div", {
    className: "pointer-events-none absolute inset-y-0 left-0 w-32 bg-gradient-to-r from-[#0A0B0E] to-transparent",
    "x-file-name": "Marquee",
    "x-line-number": "20",
    "x-column": "4",
    "x-component": "div",
    "x-id": "Marquee_20_4",
    "x-dynamic": "false"
  }, void 0, false, {
    fileName: _jsxFileName,
    lineNumber: 20,
    columnNumber: 5
  }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_1__.jsxDEV)("div", {
    className: "pointer-events-none absolute inset-y-0 right-0 w-32 bg-gradient-to-l from-[#0A0B0E] to-transparent",
    "x-file-name": "Marquee",
    "x-line-number": "21",
    "x-column": "4",
    "x-component": "div",
    "x-id": "Marquee_21_4",
    "x-dynamic": "false"
  }, void 0, false, {
    fileName: _jsxFileName,
    lineNumber: 21,
    columnNumber: 5
  }, undefined)]
}, void 0, true, {
  fileName: _jsxFileName,
  lineNumber: 15,
  columnNumber: 3
}, undefined);
_c2 = Marquee;
var _c, _c2;
__webpack_require__.$Refresh$.register(_c, "Row");
__webpack_require__.$Refresh$.register(_c2, "Marquee");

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
