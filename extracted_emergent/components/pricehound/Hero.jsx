components/pricehound/Hero.jsx"
/*!********************************************!*\
  !*** ./src/components/pricehound/Hero.jsx ***!
  \********************************************/
(module, __webpack_exports__, __webpack_require__) {

"use strict";
__webpack_require__.r(__webpack_exports__);
/* harmony export */ __webpack_require__.d(__webpack_exports__, {
/* harmony export */   Hero: () => (/* binding */ Hero)
/* harmony export */ });
/* harmony import */ var framer_motion__WEBPACK_IMPORTED_MODULE_0__ = __webpack_require__(/*! framer-motion */ "./node_modules/framer-motion/dist/es/render/components/motion/proxy.mjs");
/* harmony import */ var framer_motion__WEBPACK_IMPORTED_MODULE_1__ = __webpack_require__(/*! framer-motion */ "./node_modules/framer-motion/dist/es/value/use-scroll.mjs");
/* harmony import */ var framer_motion__WEBPACK_IMPORTED_MODULE_2__ = __webpack_require__(/*! framer-motion */ "./node_modules/framer-motion/dist/es/value/use-transform.mjs");
/* harmony import */ var react__WEBPACK_IMPORTED_MODULE_3__ = __webpack_require__(/*! react */ "./node_modules/react/index.js");
/* harmony import */ var react__WEBPACK_IMPORTED_MODULE_3___default = /*#__PURE__*/__webpack_require__.n(react__WEBPACK_IMPORTED_MODULE_3__);
/* harmony import */ var _atoms__WEBPACK_IMPORTED_MODULE_4__ = __webpack_require__(/*! ./atoms */ "./src/components/pricehound/atoms.jsx");
/* harmony import */ var _HeroSpotlight__WEBPACK_IMPORTED_MODULE_5__ = __webpack_require__(/*! ./HeroSpotlight */ "./src/components/pricehound/HeroSpotlight.jsx");
/* harmony import */ var _ArbitrageStream__WEBPACK_IMPORTED_MODULE_6__ = __webpack_require__(/*! ./ArbitrageStream */ "./src/components/pricehound/ArbitrageStream.jsx");
/* harmony import */ var react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__ = __webpack_require__(/*! react/jsx-dev-runtime */ "./node_modules/react/jsx-dev-runtime.js");
/* provided dependency */ var __react_refresh_utils__ = __webpack_require__(/*! ./node_modules/@pmmmwh/react-refresh-webpack-plugin/lib/runtime/RefreshUtils.js */ "./node_modules/@pmmmwh/react-refresh-webpack-plugin/lib/runtime/RefreshUtils.js");
__webpack_require__.$Refresh$.runtime = __webpack_require__(/*! ./node_modules/react-refresh/runtime.js */ "./node_modules/react-refresh/runtime.js");

var _jsxFileName = "/app/frontend/src/components/pricehound/Hero.jsx",
  _s = __webpack_require__.$Refresh$.signature();






const Line = ({
  children,
  delay
}) => /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)("span", {
  className: "block overflow-hidden pb-[0.08em]",
  "x-file-name": "Hero",
  "x-line-number": "8",
  "x-column": "2",
  "x-component": "span",
  "x-id": "Hero_8_2",
  "x-dynamic": "false",
  children: /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)(framer_motion__WEBPACK_IMPORTED_MODULE_0__.motion.span, {
    className: "block",
    initial: {
      y: "110%"
    },
    animate: {
      y: 0
    },
    transition: {
      duration: 1.1,
      ease: _atoms__WEBPACK_IMPORTED_MODULE_4__.EASE,
      delay
    },
    "x-file-name": "Hero",
    "x-line-number": "9",
    "x-column": "4",
    "x-component": "span",
    "x-id": "Hero_9_4",
    "x-dynamic": "true",
    "x-source-type": "prop",
    "x-source-var": "children",
    "x-source-editable": "false",
    children: children
  }, void 0, false, {
    fileName: _jsxFileName,
    lineNumber: 9,
    columnNumber: 5
  }, undefined)
}, void 0, false, {
  fileName: _jsxFileName,
  lineNumber: 8,
  columnNumber: 3
}, undefined);
_c = Line;
const today = new Date().toLocaleDateString("en-US", {
  weekday: "long",
  month: "long",
  day: "numeric"
});
const Hero = () => {
  _s();
  const ref = (0,react__WEBPACK_IMPORTED_MODULE_3__.useRef)(null);
  const {
    scrollYProgress
  } = (0,framer_motion__WEBPACK_IMPORTED_MODULE_1__.useScroll)({
    target: ref,
    offset: ["start start", "end start"]
  });
  const headY = (0,framer_motion__WEBPACK_IMPORTED_MODULE_2__.useTransform)(scrollYProgress, [0, 1], [0, -120]);
  const headO = (0,framer_motion__WEBPACK_IMPORTED_MODULE_2__.useTransform)(scrollYProgress, [0, 0.5], [1, 0.2]);
  return /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)("section", {
    ref: ref,
    className: "relative pt-32 sm:pt-40",
    "data-testid": "hero-section",
    "x-file-name": "Hero",
    "x-line-number": "24",
    "x-column": "4",
    "x-component": "section",
    "x-id": "Hero_24_4",
    "x-dynamic": "false",
    children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)(framer_motion__WEBPACK_IMPORTED_MODULE_0__.motion.div, {
      style: {
        y: headY,
        opacity: headO
      },
      className: "mx-auto max-w-[1400px] px-5 sm:px-8",
      "x-file-name": "Hero",
      "x-line-number": "25",
      "x-column": "6",
      "x-component": "div",
      "x-id": "Hero_25_6",
      "x-dynamic": "false",
      children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)(framer_motion__WEBPACK_IMPORTED_MODULE_0__.motion.div, {
        initial: {
          opacity: 0
        },
        animate: {
          opacity: 1
        },
        transition: {
          delay: 0.3,
          duration: 1
        },
        className: "mb-8 flex flex-wrap items-center gap-x-6 gap-y-2 text-xs font-medium uppercase tracking-[0.22em] text-slate-400",
        "x-file-name": "Hero",
        "x-line-number": "26",
        "x-column": "8",
        "x-component": "div",
        "x-id": "Hero_26_8",
        "x-dynamic": "false",
        children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)("span", {
          className: "flex items-center gap-2 text-emerald-300",
          "x-file-name": "Hero",
          "x-line-number": "27",
          "x-column": "10",
          "x-component": "span",
          "x-id": "Hero_27_10",
          "x-dynamic": "false",
          children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)("span", {
            className: "relative flex h-2 w-2",
            "x-file-name": "Hero",
            "x-line-number": "28",
            "x-column": "12",
            "x-component": "span",
            "x-id": "Hero_28_12",
            "x-dynamic": "false",
            children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)("span", {
              className: "absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-70",
              "x-file-name": "Hero",
              "x-line-number": "28",
              "x-column": "52",
              "x-component": "span",
              "x-id": "Hero_28_52",
              "x-dynamic": "false"
            }, void 0, false, {
              fileName: _jsxFileName,
              lineNumber: 28,
              columnNumber: 53
            }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)("span", {
              className: "relative inline-flex h-2 w-2 rounded-full bg-emerald-400",
              "x-file-name": "Hero",
              "x-line-number": "28",
              "x-column": "159",
              "x-component": "span",
              "x-id": "Hero_28_159",
              "x-dynamic": "false"
            }, void 0, false, {
              fileName: _jsxFileName,
              lineNumber: 28,
              columnNumber: 160
            }, undefined)]
          }, void 0, true, {
            fileName: _jsxFileName,
            lineNumber: 28,
            columnNumber: 13
          }, undefined), "Live \xB7 850 stores sniffed"]
        }, void 0, true, {
          fileName: _jsxFileName,
          lineNumber: 27,
          columnNumber: 11
        }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)("span", {
          "data-testid": "hero-date",
          "x-file-name": "Hero",
          "x-line-number": "31",
          "x-column": "10",
          "x-component": "span",
          "x-id": "Hero_31_10",
          "x-dynamic": "true",
          "x-source-type": "unknown",
          "x-source-var": "today",
          "x-source-editable": "false",
          children: today
        }, void 0, false, {
          fileName: _jsxFileName,
          lineNumber: 31,
          columnNumber: 11
        }, undefined)]
      }, void 0, true, {
        fileName: _jsxFileName,
        lineNumber: 26,
        columnNumber: 9
      }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)("div", {
        className: "grid items-end gap-8 lg:grid-cols-12",
        "x-file-name": "Hero",
        "x-line-number": "33",
        "x-column": "8",
        "x-component": "div",
        "x-id": "Hero_33_8",
        "x-dynamic": "false",
        children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)("h1", {
          className: "font-display text-[15vw] font-extrabold leading-[0.86] tracking-[-0.045em] text-white sm:text-[12vw] lg:col-span-9 lg:text-[9.2rem]",
          "data-testid": "hero-headline",
          "x-file-name": "Hero",
          "x-line-number": "34",
          "x-column": "10",
          "x-component": "h1",
          "x-id": "Hero_34_10",
          "x-dynamic": "false",
          children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)(Line, {
            delay: 0.25,
            "x-file-name": "Hero",
            "x-line-number": "35",
            "x-column": "12",
            "x-component": "Line",
            "x-id": "Hero_35_12",
            "x-dynamic": "false",
            children: "Drops of"
          }, void 0, false, {
            fileName: _jsxFileName,
            lineNumber: 35,
            columnNumber: 13
          }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)(Line, {
            delay: 0.4,
            "x-file-name": "Hero",
            "x-line-number": "36",
            "x-column": "12",
            "x-component": "Line",
            "x-id": "Hero_36_12",
            "x-dynamic": "false",
            children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)("span", {
              className: "font-serif font-normal italic tracking-[-0.02em] text-emerald-300",
              "x-file-name": "Hero",
              "x-line-number": "37",
              "x-column": "14",
              "x-component": "span",
              "x-id": "Hero_37_14",
              "x-dynamic": "false",
              children: "the Day"
            }, void 0, false, {
              fileName: _jsxFileName,
              lineNumber: 37,
              columnNumber: 15
            }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)("span", {
              className: "text-emerald-400",
              "x-file-name": "Hero",
              "x-line-number": "38",
              "x-column": "14",
              "x-component": "span",
              "x-id": "Hero_38_14",
              "x-dynamic": "false",
              children: "."
            }, void 0, false, {
              fileName: _jsxFileName,
              lineNumber: 38,
              columnNumber: 15
            }, undefined)]
          }, void 0, true, {
            fileName: _jsxFileName,
            lineNumber: 36,
            columnNumber: 13
          }, undefined)]
        }, void 0, true, {
          fileName: _jsxFileName,
          lineNumber: 34,
          columnNumber: 11
        }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)(framer_motion__WEBPACK_IMPORTED_MODULE_0__.motion.p, {
          initial: {
            opacity: 0,
            y: 20
          },
          animate: {
            opacity: 1,
            y: 0
          },
          transition: {
            delay: 0.9,
            duration: 0.9,
            ease: _atoms__WEBPACK_IMPORTED_MODULE_4__.EASE
          },
          className: "max-w-sm pb-4 text-base leading-relaxed text-slate-400 lg:col-span-3",
          "x-file-name": "Hero",
          "x-line-number": "41",
          "x-column": "10",
          "x-component": "p",
          "x-id": "Hero_41_10",
          "x-dynamic": "false",
          children: "The hound watches every shelf, every hour. You only see prices worth pouncing on \u2014 verified, compared, and ranked by how much you keep."
        }, void 0, false, {
          fileName: _jsxFileName,
          lineNumber: 41,
          columnNumber: 11
        }, undefined)]
      }, void 0, true, {
        fileName: _jsxFileName,
        lineNumber: 33,
        columnNumber: 9
      }, undefined)]
    }, void 0, true, {
      fileName: _jsxFileName,
      lineNumber: 25,
      columnNumber: 7
    }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)("div", {
      className: "mx-auto mt-14 grid max-w-[1400px] grid-cols-1 gap-5 px-5 sm:px-8 lg:mt-20 lg:grid-cols-5",
      "x-file-name": "Hero",
      "x-line-number": "47",
      "x-column": "6",
      "x-component": "div",
      "x-id": "Hero_47_6",
      "x-dynamic": "false",
      children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)(framer_motion__WEBPACK_IMPORTED_MODULE_0__.motion.div, {
        initial: {
          opacity: 0,
          y: 60
        },
        animate: {
          opacity: 1,
          y: 0
        },
        transition: {
          delay: 0.7,
          duration: 1.1,
          ease: _atoms__WEBPACK_IMPORTED_MODULE_4__.EASE
        },
        className: "lg:col-span-3",
        "x-file-name": "Hero",
        "x-line-number": "48",
        "x-column": "8",
        "x-component": "div",
        "x-id": "Hero_48_8",
        "x-dynamic": "false",
        children: /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)(_HeroSpotlight__WEBPACK_IMPORTED_MODULE_5__.HeroSpotlight, {
          "x-file-name": "Hero",
          "x-line-number": "49",
          "x-column": "10",
          "x-component": "HeroSpotlight",
          "x-id": "Hero_49_10",
          "x-dynamic": "true"
        }, void 0, false, {
          fileName: _jsxFileName,
          lineNumber: 49,
          columnNumber: 11
        }, undefined)
      }, void 0, false, {
        fileName: _jsxFileName,
        lineNumber: 48,
        columnNumber: 9
      }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)(framer_motion__WEBPACK_IMPORTED_MODULE_0__.motion.div, {
        initial: {
          opacity: 0,
          y: 60
        },
        animate: {
          opacity: 1,
          y: 0
        },
        transition: {
          delay: 0.85,
          duration: 1.1,
          ease: _atoms__WEBPACK_IMPORTED_MODULE_4__.EASE
        },
        className: "lg:col-span-2",
        "x-file-name": "Hero",
        "x-line-number": "51",
        "x-column": "8",
        "x-component": "div",
        "x-id": "Hero_51_8",
        "x-dynamic": "false",
        children: /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)(_ArbitrageStream__WEBPACK_IMPORTED_MODULE_6__.ArbitrageStream, {
          "x-file-name": "Hero",
          "x-line-number": "52",
          "x-column": "10",
          "x-component": "ArbitrageStream",
          "x-id": "Hero_52_10",
          "x-dynamic": "true"
        }, void 0, false, {
          fileName: _jsxFileName,
          lineNumber: 52,
          columnNumber: 11
        }, undefined)
      }, void 0, false, {
        fileName: _jsxFileName,
        lineNumber: 51,
        columnNumber: 9
      }, undefined)]
    }, void 0, true, {
      fileName: _jsxFileName,
      lineNumber: 47,
      columnNumber: 7
    }, undefined)]
  }, void 0, true, {
    fileName: _jsxFileName,
    lineNumber: 24,
    columnNumber: 5
  }, undefined);
};
_s(Hero, "Uz6Cp+OHu/oxDAfhJkW8Tvw1ozo=", false, function () {
  return [framer_motion__WEBPACK_IMPORTED_MODULE_1__.useScroll, framer_motion__WEBPACK_IMPORTED_MODULE_2__.useTransform, framer_motion__WEBPACK_IMPORTED_MODULE_2__.useTransform];
});
_c2 = Hero;
var _c, _c2;
__webpack_require__.$Refresh$.register(_c, "Line");
__webpack_require__.$Refresh$.register(_c2, "Hero");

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
