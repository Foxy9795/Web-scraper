components/pricehound/atoms.jsx"
/*!*********************************************!*\
  !*** ./src/components/pricehound/atoms.jsx ***!
  \*********************************************/
(module, __webpack_exports__, __webpack_require__) {

"use strict";
__webpack_require__.r(__webpack_exports__);
/* harmony export */ __webpack_require__.d(__webpack_exports__, {
/* harmony export */   EASE: () => (/* binding */ EASE),
/* harmony export */   Price: () => (/* binding */ Price),
/* harmony export */   ProductPod: () => (/* binding */ ProductPod),
/* harmony export */   Reveal: () => (/* binding */ Reveal),
/* harmony export */   SavingsBadge: () => (/* binding */ SavingsBadge),
/* harmony export */   StoreMark: () => (/* binding */ StoreMark)
/* harmony export */ });
/* harmony import */ var framer_motion__WEBPACK_IMPORTED_MODULE_0__ = __webpack_require__(/*! framer-motion */ "./node_modules/framer-motion/dist/es/components/AnimatePresence/index.mjs");
/* harmony import */ var framer_motion__WEBPACK_IMPORTED_MODULE_1__ = __webpack_require__(/*! framer-motion */ "./node_modules/framer-motion/dist/es/render/components/motion/proxy.mjs");
/* harmony import */ var _data__WEBPACK_IMPORTED_MODULE_2__ = __webpack_require__(/*! ./data */ "./src/components/pricehound/data.js");
/* harmony import */ var _PriceHoundContext__WEBPACK_IMPORTED_MODULE_3__ = __webpack_require__(/*! ./PriceHoundContext */ "./src/components/pricehound/PriceHoundContext.jsx");
/* harmony import */ var react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_4__ = __webpack_require__(/*! react/jsx-dev-runtime */ "./node_modules/react/jsx-dev-runtime.js");
/* provided dependency */ var __react_refresh_utils__ = __webpack_require__(/*! ./node_modules/@pmmmwh/react-refresh-webpack-plugin/lib/runtime/RefreshUtils.js */ "./node_modules/@pmmmwh/react-refresh-webpack-plugin/lib/runtime/RefreshUtils.js");
__webpack_require__.$Refresh$.runtime = __webpack_require__(/*! ./node_modules/react-refresh/runtime.js */ "./node_modules/react-refresh/runtime.js");

var _jsxFileName = "/app/frontend/src/components/pricehound/atoms.jsx",
  _s = __webpack_require__.$Refresh$.signature();




const EASE = [0.22, 1, 0.36, 1];
const Price = ({
  usd,
  className = "",
  testId
}) => {
  _s();
  const {
    format,
    currency
  } = (0,_PriceHoundContext__WEBPACK_IMPORTED_MODULE_3__.usePH)();
  return /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_4__.jsxDEV)("span", {
    className: `relative inline-flex overflow-hidden tabular-nums ${className}`,
    "data-testid": testId,
    "x-file-name": "atoms",
    "x-line-number": "10",
    "x-column": "4",
    "x-component": "span",
    "x-id": "atoms_10_4",
    "x-dynamic": "false",
    children: /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_4__.jsxDEV)(framer_motion__WEBPACK_IMPORTED_MODULE_0__.AnimatePresence, {
      mode: "popLayout",
      initial: false,
      "x-file-name": "atoms",
      "x-line-number": "11",
      "x-column": "6",
      "x-component": "AnimatePresence",
      "x-id": "atoms_11_6",
      "x-dynamic": "false",
      children: /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_4__.jsxDEV)(framer_motion__WEBPACK_IMPORTED_MODULE_1__.motion.span, {
        initial: {
          y: "100%",
          opacity: 0
        },
        animate: {
          y: 0,
          opacity: 1
        },
        exit: {
          y: "-100%",
          opacity: 0
        },
        transition: {
          duration: 0.45,
          ease: EASE
        },
        className: "inline-block",
        "x-file-name": "atoms",
        "x-line-number": "12",
        "x-column": "8",
        "x-component": "span",
        "x-id": "atoms_12_8",
        "x-dynamic": "true",
        "x-source-type": "computed",
        "x-source-editable": "false",
        children: format(usd)
      }, currency + usd, false, {
        fileName: _jsxFileName,
        lineNumber: 12,
        columnNumber: 9
      }, undefined)
    }, void 0, false, {
      fileName: _jsxFileName,
      lineNumber: 11,
      columnNumber: 7
    }, undefined)
  }, void 0, false, {
    fileName: _jsxFileName,
    lineNumber: 10,
    columnNumber: 5
  }, undefined);
};
_s(Price, "WDC9dFjNmMXxLPjsvMFq+7zy5Dg=", false, function () {
  return [_PriceHoundContext__WEBPACK_IMPORTED_MODULE_3__.usePH];
});
_c = Price;
const StoreMark = ({
  id,
  size = 22
}) => {
  const s = _data__WEBPACK_IMPORTED_MODULE_2__.STORES[id];
  if (!s) return null;
  return /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_4__.jsxDEV)("span", {
    className: "inline-flex shrink-0 items-center justify-center rounded-full font-display font-extrabold leading-none ring-1 ring-white/10",
    style: {
      width: size,
      height: size,
      background: s.bg,
      color: s.fg,
      fontSize: size * (s.short.length > 2 ? 0.3 : 0.42)
    },
    "aria-label": s.name,
    "x-file-name": "atoms",
    "x-line-number": "31",
    "x-column": "4",
    "x-component": "span",
    "x-id": "atoms_31_4",
    "x-dynamic": "true",
    "x-source-type": "computed",
    "x-source-editable": "false",
    children: id === "apple" ? /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_4__.jsxDEV)("svg", {
      viewBox: "0 0 24 24",
      width: size * 0.5,
      height: size * 0.5,
      fill: "currentColor",
      "x-file-name": "atoms",
      "x-line-number": "37",
      "x-column": "8",
      "x-component": "svg",
      "x-id": "atoms_37_8",
      "x-dynamic": "false",
      children: /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_4__.jsxDEV)("path", {
        d: "M16.4 12.6c0-2.4 2-3.5 2-3.6-1.1-1.6-2.8-1.8-3.4-1.8-1.4-.1-2.8.9-3.5.9-.7 0-1.8-.9-3-.8-1.5 0-3 .9-3.8 2.3-1.6 2.8-.4 7 1.2 9.3.8 1.1 1.7 2.4 2.9 2.3 1.2 0 1.6-.7 3-.7s1.8.7 3 .7c1.3 0 2.1-1.1 2.8-2.3.9-1.3 1.3-2.6 1.3-2.6s-2.5-1-2.5-3.7zM14.1 5.5c.6-.8 1.1-1.8 1-2.9-.9 0-2.1.6-2.7 1.4-.6.7-1.1 1.8-1 2.8 1 .1 2.1-.5 2.7-1.3z",
        "x-file-name": "atoms",
        "x-line-number": "37",
        "x-column": "92",
        "x-component": "path",
        "x-id": "atoms_37_92",
        "x-dynamic": "false"
      }, void 0, false, {
        fileName: _jsxFileName,
        lineNumber: 37,
        columnNumber: 93
      }, undefined)
    }, void 0, false, {
      fileName: _jsxFileName,
      lineNumber: 37,
      columnNumber: 9
    }, undefined) : s.short
  }, void 0, false, {
    fileName: _jsxFileName,
    lineNumber: 31,
    columnNumber: 5
  }, undefined);
};
_c2 = StoreMark;
const ProductPod = ({
  src,
  alt,
  className = "",
  imgClassName = "",
  children
}) => /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_4__.jsxDEV)("div", {
  className: `relative overflow-hidden rounded-2xl bg-white ${className}`,
  "x-file-name": "atoms",
  "x-line-number": "46",
  "x-column": "2",
  "x-component": "div",
  "x-id": "atoms_46_2",
  "x-dynamic": "true",
  "x-source-type": "prop",
  "x-source-var": "children",
  "x-source-editable": "false",
  children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_4__.jsxDEV)("img", {
    src: src,
    alt: alt,
    loading: "lazy",
    className: `h-full w-full object-contain mix-blend-multiply ${imgClassName}`,
    "x-file-name": "atoms",
    "x-line-number": "47",
    "x-column": "4",
    "x-component": "img",
    "x-id": "atoms_47_4",
    "x-dynamic": "false"
  }, void 0, false, {
    fileName: _jsxFileName,
    lineNumber: 47,
    columnNumber: 5
  }, undefined), children]
}, void 0, true, {
  fileName: _jsxFileName,
  lineNumber: 46,
  columnNumber: 3
}, undefined);
_c3 = ProductPod;
const Reveal = ({
  children,
  delay = 0,
  className = "",
  y = 32
}) => /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_4__.jsxDEV)(framer_motion__WEBPACK_IMPORTED_MODULE_1__.motion.div, {
  initial: {
    opacity: 0,
    y
  },
  whileInView: {
    opacity: 1,
    y: 0
  },
  viewport: {
    once: true,
    margin: "-80px"
  },
  transition: {
    duration: 0.9,
    delay,
    ease: EASE
  },
  className: className,
  "x-file-name": "atoms",
  "x-line-number": "53",
  "x-column": "2",
  "x-component": "div",
  "x-id": "atoms_53_2",
  "x-dynamic": "true",
  "x-source-type": "prop",
  "x-source-var": "children",
  "x-source-editable": "false",
  children: children
}, void 0, false, {
  fileName: _jsxFileName,
  lineNumber: 53,
  columnNumber: 3
}, undefined);
_c4 = Reveal;
const SavingsBadge = ({
  pct,
  size = "md",
  tone = "emerald",
  testId
}) => {
  const sizes = {
    sm: "px-2.5 py-1 text-xs",
    md: "px-3.5 py-1.5 text-sm",
    xl: "px-6 py-3 text-3xl sm:text-4xl"
  };
  const tones = {
    emerald: "bg-emerald-400 text-[#04140D] shadow-[0_8px_30px_-6px_rgba(16,185,129,0.65),inset_0_-3px_0_rgba(0,0,0,0.18)]",
    amber: "bg-amber-400 text-[#1A1003] shadow-[0_8px_30px_-6px_rgba(245,158,11,0.6),inset_0_-3px_0_rgba(0,0,0,0.18)]"
  };
  return /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_4__.jsxDEV)(framer_motion__WEBPACK_IMPORTED_MODULE_1__.motion.span, {
    whileHover: {
      scale: 1.06,
      rotate: -2
    },
    whileTap: {
      scale: 0.92,
      y: 2
    },
    transition: {
      type: "spring",
      stiffness: 500,
      damping: 18
    },
    className: `inline-flex cursor-default select-none items-center rounded-full font-display font-extrabold tracking-tight ${sizes[size]} ${tones[tone]}`,
    "data-testid": testId,
    "x-file-name": "atoms",
    "x-line-number": "71",
    "x-column": "4",
    "x-component": "span",
    "x-id": "atoms_71_4",
    "x-dynamic": "true",
    "x-source-type": "prop",
    "x-source-var": "pct",
    "x-source-editable": "false",
    children: ["\u2212", /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_4__.jsxDEV)("span", {
      "data-ve-dynamic": "true",
      "x-excluded": "true",
      style: {
        display: "contents"
      },
      "x-file-name": "atoms",
      "x-line-number": "71",
      "x-column": "4",
      "x-component": "span",
      "x-id": "atoms_71_4_expr1",
      "x-dynamic": "true",
      "x-source-type": "prop",
      "x-source-var": "pct",
      "x-source-editable": "false",
      children: pct
    }, void 0, false), "%", /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_4__.jsxDEV)("span", {
      "data-ve-dynamic": "true",
      "x-excluded": "true",
      style: {
        display: "contents"
      },
      "x-file-name": "atoms",
      "x-line-number": "71",
      "x-column": "4",
      "x-component": "span",
      "x-id": "atoms_71_4_expr3",
      "x-dynamic": "true",
      "x-source-type": "computed",
      "x-source-editable": "false",
      children: size === "xl" && /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_4__.jsxDEV)("span", {
        className: "ml-2 text-base font-bold tracking-wide sm:text-lg",
        "x-file-name": "atoms",
        "x-line-number": "78",
        "x-column": "31",
        "x-component": "span",
        "x-id": "atoms_78_31",
        "x-dynamic": "false",
        children: "OFF"
      }, void 0, false, {
        fileName: _jsxFileName,
        lineNumber: 78,
        columnNumber: 32
      }, undefined)
    }, void 0, false)]
  }, void 0, true, {
    fileName: _jsxFileName,
    lineNumber: 71,
    columnNumber: 5
  }, undefined);
};
_c5 = SavingsBadge;
var _c, _c2, _c3, _c4, _c5;
__webpack_require__.$Refresh$.register(_c, "Price");
__webpack_require__.$Refresh$.register(_c2, "StoreMark");
__webpack_require__.$Refresh$.register(_c3, "ProductPod");
__webpack_require__.$Refresh$.register(_c4, "Reveal");
__webpack_require__.$Refresh$.register(_c5, "SavingsBadge");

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
