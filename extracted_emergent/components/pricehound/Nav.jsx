components/pricehound/Nav.jsx"
/*!*******************************************!*\
  !*** ./src/components/pricehound/Nav.jsx ***!
  \*******************************************/
(module, __webpack_exports__, __webpack_require__) {

"use strict";
__webpack_require__.r(__webpack_exports__);
/* harmony export */ __webpack_require__.d(__webpack_exports__, {
/* harmony export */   Nav: () => (/* binding */ Nav)
/* harmony export */ });
/* harmony import */ var framer_motion__WEBPACK_IMPORTED_MODULE_0__ = __webpack_require__(/*! framer-motion */ "./node_modules/framer-motion/dist/es/render/components/motion/proxy.mjs");
/* harmony import */ var lucide_react__WEBPACK_IMPORTED_MODULE_1__ = __webpack_require__(/*! lucide-react */ "./node_modules/lucide-react/dist/esm/icons/plus.js");
/* harmony import */ var _Logo__WEBPACK_IMPORTED_MODULE_2__ = __webpack_require__(/*! ./Logo */ "./src/components/pricehound/Logo.jsx");
/* harmony import */ var _CurrencySelect__WEBPACK_IMPORTED_MODULE_3__ = __webpack_require__(/*! ./CurrencySelect */ "./src/components/pricehound/CurrencySelect.jsx");
/* harmony import */ var _atoms__WEBPACK_IMPORTED_MODULE_4__ = __webpack_require__(/*! ./atoms */ "./src/components/pricehound/atoms.jsx");
/* harmony import */ var react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_5__ = __webpack_require__(/*! react/jsx-dev-runtime */ "./node_modules/react/jsx-dev-runtime.js");
/* provided dependency */ var __react_refresh_utils__ = __webpack_require__(/*! ./node_modules/@pmmmwh/react-refresh-webpack-plugin/lib/runtime/RefreshUtils.js */ "./node_modules/@pmmmwh/react-refresh-webpack-plugin/lib/runtime/RefreshUtils.js");
__webpack_require__.$Refresh$.runtime = __webpack_require__(/*! ./node_modules/react-refresh/runtime.js */ "./node_modules/react-refresh/runtime.js");

var _jsxFileName = "/app/frontend/src/components/pricehound/Nav.jsx";






const LINKS = [{
  id: "catalog",
  label: "Catalog"
}, {
  id: "settings",
  label: "Settings"
}];
const Nav = ({
  view,
  setView,
  onTrack
}) => /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_5__.jsxDEV)(framer_motion__WEBPACK_IMPORTED_MODULE_0__.motion.header, {
  initial: {
    y: -40,
    opacity: 0
  },
  animate: {
    y: 0,
    opacity: 1
  },
  transition: {
    duration: 0.9,
    ease: _atoms__WEBPACK_IMPORTED_MODULE_4__.EASE,
    delay: 0.1
  },
  className: "fixed inset-x-0 top-0 z-50 border-b border-white/[0.07] bg-[#0A0B0E]/75 backdrop-blur-xl",
  "data-testid": "top-nav",
  "x-file-name": "Nav",
  "x-line-number": "13",
  "x-column": "2",
  "x-component": "header",
  "x-id": "Nav_13_2",
  "x-dynamic": "false",
  children: /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_5__.jsxDEV)("div", {
    className: "mx-auto flex h-[68px] max-w-[1400px] items-center justify-between px-5 sm:px-8",
    "x-file-name": "Nav",
    "x-line-number": "20",
    "x-column": "4",
    "x-component": "div",
    "x-id": "Nav_20_4",
    "x-dynamic": "false",
    children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_5__.jsxDEV)("div", {
      className: "flex items-center gap-8 sm:gap-12",
      "x-file-name": "Nav",
      "x-line-number": "21",
      "x-column": "6",
      "x-component": "div",
      "x-id": "Nav_21_6",
      "x-dynamic": "false",
      children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_5__.jsxDEV)(_Logo__WEBPACK_IMPORTED_MODULE_2__.Logo, {
        onClick: () => setView("catalog"),
        "x-file-name": "Nav",
        "x-line-number": "22",
        "x-column": "8",
        "x-component": "Logo",
        "x-id": "Nav_22_8",
        "x-dynamic": "true"
      }, void 0, false, {
        fileName: _jsxFileName,
        lineNumber: 22,
        columnNumber: 9
      }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_5__.jsxDEV)("nav", {
        className: "flex items-center gap-1",
        "x-file-name": "Nav",
        "x-line-number": "23",
        "x-column": "8",
        "x-component": "nav",
        "x-id": "Nav_23_8",
        "x-dynamic": "true",
        "x-source-type": "computed",
        "x-source-editable": "false",
        children: LINKS.map(l => /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_5__.jsxDEV)("button", {
          onClick: () => setView(l.id),
          className: `relative rounded-full px-4 py-2 text-sm font-medium transition-colors duration-300 ${view === l.id ? "text-white" : "text-slate-400 hover:text-white"}`,
          "data-testid": `nav-link-${l.id}`,
          "x-file-name": "Nav",
          "x-line-number": "25",
          "x-column": "12",
          "x-component": "button",
          "x-id": "Nav_25_12",
          "x-dynamic": "true",
          "x-source-type": "computed",
          "x-source-editable": "false",
          children: [view === l.id && /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_5__.jsxDEV)(framer_motion__WEBPACK_IMPORTED_MODULE_0__.motion.span, {
            layoutId: "nav-pill",
            className: "absolute inset-0 rounded-full bg-white/[0.08] ring-1 ring-white/10",
            transition: {
              type: "spring",
              stiffness: 400,
              damping: 32
            },
            "x-file-name": "Nav",
            "x-line-number": "32",
            "x-column": "16",
            "x-component": "span",
            "x-id": "Nav_32_16",
            "x-dynamic": "false"
          }, void 0, false, {
            fileName: _jsxFileName,
            lineNumber: 32,
            columnNumber: 17
          }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_5__.jsxDEV)("span", {
            className: "relative",
            "x-file-name": "Nav",
            "x-line-number": "34",
            "x-column": "14",
            "x-component": "span",
            "x-id": "Nav_34_14",
            "x-dynamic": "true",
            "x-source-type": "static-imported",
            "x-source-var": "LINKS",
            "x-source-file-abs": "/app/frontend/src/components/pricehound/Nav.jsx",
            "x-source-line": "7",
            "x-source-path": "label",
            "x-source-editable": "true",
            "x-array-var": "LINKS",
            "x-array-line": "7",
            "x-array-item-param": "l",
            children: l.label
          }, void 0, false, {
            fileName: _jsxFileName,
            lineNumber: 34,
            columnNumber: 15
          }, undefined)]
        }, l.id, true, {
          fileName: _jsxFileName,
          lineNumber: 25,
          columnNumber: 13
        }, undefined))
      }, void 0, false, {
        fileName: _jsxFileName,
        lineNumber: 23,
        columnNumber: 9
      }, undefined)]
    }, void 0, true, {
      fileName: _jsxFileName,
      lineNumber: 21,
      columnNumber: 7
    }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_5__.jsxDEV)("div", {
      className: "flex items-center gap-2.5 sm:gap-3",
      "x-file-name": "Nav",
      "x-line-number": "39",
      "x-column": "6",
      "x-component": "div",
      "x-id": "Nav_39_6",
      "x-dynamic": "false",
      children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_5__.jsxDEV)(_CurrencySelect__WEBPACK_IMPORTED_MODULE_3__.CurrencySelect, {
        "x-file-name": "Nav",
        "x-line-number": "40",
        "x-column": "8",
        "x-component": "CurrencySelect",
        "x-id": "Nav_40_8",
        "x-dynamic": "true",
        "x-excluded": "true"
      }, void 0, false, {
        fileName: _jsxFileName,
        lineNumber: 40,
        columnNumber: 9
      }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_5__.jsxDEV)(framer_motion__WEBPACK_IMPORTED_MODULE_0__.motion.button, {
        whileHover: {
          y: -2
        },
        whileTap: {
          scale: 0.95
        },
        onClick: onTrack,
        className: "group flex items-center gap-1.5 rounded-full bg-white px-4 py-2.5 text-sm font-semibold text-[#0A0B0E] shadow-[0_0_0_1px_rgba(255,255,255,0.4),0_10px_30px_-10px_rgba(16,185,129,0.7)] transition-colors duration-300 hover:bg-emerald-300",
        "data-testid": "nav-track-product-btn",
        "x-file-name": "Nav",
        "x-line-number": "41",
        "x-column": "8",
        "x-component": "button",
        "x-id": "Nav_41_8",
        "x-dynamic": "false",
        children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_5__.jsxDEV)(lucide_react__WEBPACK_IMPORTED_MODULE_1__["default"], {
          className: "h-4 w-4 transition-transform duration-500 group-hover:rotate-90",
          strokeWidth: 2.5
        }, void 0, false, {
          fileName: _jsxFileName,
          lineNumber: 48,
          columnNumber: 11
        }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_5__.jsxDEV)("span", {
          className: "hidden sm:inline",
          "x-file-name": "Nav",
          "x-line-number": "49",
          "x-column": "10",
          "x-component": "span",
          "x-id": "Nav_49_10",
          "x-dynamic": "false",
          children: "Track Product"
        }, void 0, false, {
          fileName: _jsxFileName,
          lineNumber: 49,
          columnNumber: 11
        }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_5__.jsxDEV)("span", {
          className: "sm:hidden",
          "x-file-name": "Nav",
          "x-line-number": "50",
          "x-column": "10",
          "x-component": "span",
          "x-id": "Nav_50_10",
          "x-dynamic": "false",
          children: "Track"
        }, void 0, false, {
          fileName: _jsxFileName,
          lineNumber: 50,
          columnNumber: 11
        }, undefined)]
      }, void 0, true, {
        fileName: _jsxFileName,
        lineNumber: 41,
        columnNumber: 9
      }, undefined)]
    }, void 0, true, {
      fileName: _jsxFileName,
      lineNumber: 39,
      columnNumber: 7
    }, undefined)]
  }, void 0, true, {
    fileName: _jsxFileName,
    lineNumber: 20,
    columnNumber: 5
  }, undefined)
}, void 0, false, {
  fileName: _jsxFileName,
  lineNumber: 13,
  columnNumber: 3
}, undefined);
_c = Nav;
var _c;
__webpack_require__.$Refresh$.register(_c, "Nav");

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
