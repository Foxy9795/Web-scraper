components/pricehound/cards/CardShell.jsx"
/*!*******************************************************!*\
  !*** ./src/components/pricehound/cards/CardShell.jsx ***!
  \*******************************************************/
(module, __webpack_exports__, __webpack_require__) {

"use strict";
__webpack_require__.r(__webpack_exports__);
/* harmony export */ __webpack_require__.d(__webpack_exports__, {
/* harmony export */   CardShell: () => (/* binding */ CardShell)
/* harmony export */ });
/* harmony import */ var framer_motion__WEBPACK_IMPORTED_MODULE_0__ = __webpack_require__(/*! framer-motion */ "./node_modules/framer-motion/dist/es/render/components/motion/proxy.mjs");
/* harmony import */ var react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_1__ = __webpack_require__(/*! react/jsx-dev-runtime */ "./node_modules/react/jsx-dev-runtime.js");
/* provided dependency */ var __react_refresh_utils__ = __webpack_require__(/*! ./node_modules/@pmmmwh/react-refresh-webpack-plugin/lib/runtime/RefreshUtils.js */ "./node_modules/@pmmmwh/react-refresh-webpack-plugin/lib/runtime/RefreshUtils.js");
__webpack_require__.$Refresh$.runtime = __webpack_require__(/*! ./node_modules/react-refresh/runtime.js */ "./node_modules/react-refresh/runtime.js");

var _jsxFileName = "/app/frontend/src/components/pricehound/cards/CardShell.jsx";


const CardShell = ({
  children,
  className = "",
  accent = "emerald",
  testId
}) => {
  const hover = accent === "amber" ? "hover:border-amber-400/40" : "hover:border-emerald-400/35";
  return /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_1__.jsxDEV)(framer_motion__WEBPACK_IMPORTED_MODULE_0__.motion.article, {
    whileHover: {
      y: -6
    },
    transition: {
      type: "spring",
      stiffness: 300,
      damping: 24
    },
    className: `group relative h-full overflow-hidden rounded-[28px] border border-white/10 bg-[#111217]/85 backdrop-blur-md transition-[border-color,box-shadow] duration-500 hover:shadow-[0_40px_80px_-30px_rgba(0,0,0,0.9)] ${hover} ${className}`,
    "data-testid": testId,
    "x-file-name": "CardShell",
    "x-line-number": "6",
    "x-column": "4",
    "x-component": "article",
    "x-id": "CardShell_6_4",
    "x-dynamic": "true",
    "x-source-type": "prop",
    "x-source-var": "children",
    "x-source-editable": "false",
    children: children
  }, void 0, false, {
    fileName: _jsxFileName,
    lineNumber: 6,
    columnNumber: 5
  }, undefined);
};
_c = CardShell;
var _c;
__webpack_require__.$Refresh$.register(_c, "CardShell");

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
