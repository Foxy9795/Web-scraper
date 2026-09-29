components/pricehound/HeroSpotlight.jsx"
/*!*****************************************************!*\
  !*** ./src/components/pricehound/HeroSpotlight.jsx ***!
  \*****************************************************/
(module, __webpack_exports__, __webpack_require__) {

"use strict";
__webpack_require__.r(__webpack_exports__);
/* harmony export */ __webpack_require__.d(__webpack_exports__, {
/* harmony export */   HeroSpotlight: () => (/* binding */ HeroSpotlight)
/* harmony export */ });
/* harmony import */ var framer_motion__WEBPACK_IMPORTED_MODULE_0__ = __webpack_require__(/*! framer-motion */ "./node_modules/framer-motion/dist/es/render/components/motion/proxy.mjs");
/* harmony import */ var framer_motion__WEBPACK_IMPORTED_MODULE_1__ = __webpack_require__(/*! framer-motion */ "./node_modules/framer-motion/dist/es/value/use-motion-value.mjs");
/* harmony import */ var framer_motion__WEBPACK_IMPORTED_MODULE_2__ = __webpack_require__(/*! framer-motion */ "./node_modules/framer-motion/dist/es/value/use-spring.mjs");
/* harmony import */ var framer_motion__WEBPACK_IMPORTED_MODULE_3__ = __webpack_require__(/*! framer-motion */ "./node_modules/framer-motion/dist/es/value/use-transform.mjs");
/* harmony import */ var lucide_react__WEBPACK_IMPORTED_MODULE_4__ = __webpack_require__(/*! lucide-react */ "./node_modules/lucide-react/dist/esm/icons/bell.js");
/* harmony import */ var lucide_react__WEBPACK_IMPORTED_MODULE_5__ = __webpack_require__(/*! lucide-react */ "./node_modules/lucide-react/dist/esm/icons/trending-down.js");
/* harmony import */ var _data__WEBPACK_IMPORTED_MODULE_6__ = __webpack_require__(/*! ./data */ "./src/components/pricehound/data.js");
/* harmony import */ var _atoms__WEBPACK_IMPORTED_MODULE_7__ = __webpack_require__(/*! ./atoms */ "./src/components/pricehound/atoms.jsx");
/* harmony import */ var _PriceChart__WEBPACK_IMPORTED_MODULE_8__ = __webpack_require__(/*! ./PriceChart */ "./src/components/pricehound/PriceChart.jsx");
/* harmony import */ var _StoreChips__WEBPACK_IMPORTED_MODULE_9__ = __webpack_require__(/*! ./StoreChips */ "./src/components/pricehound/StoreChips.jsx");
/* harmony import */ var _PriceHoundContext__WEBPACK_IMPORTED_MODULE_10__ = __webpack_require__(/*! ./PriceHoundContext */ "./src/components/pricehound/PriceHoundContext.jsx");
/* harmony import */ var react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__ = __webpack_require__(/*! react/jsx-dev-runtime */ "./node_modules/react/jsx-dev-runtime.js");
/* provided dependency */ var __react_refresh_utils__ = __webpack_require__(/*! ./node_modules/@pmmmwh/react-refresh-webpack-plugin/lib/runtime/RefreshUtils.js */ "./node_modules/@pmmmwh/react-refresh-webpack-plugin/lib/runtime/RefreshUtils.js");
__webpack_require__.$Refresh$.runtime = __webpack_require__(/*! ./node_modules/react-refresh/runtime.js */ "./node_modules/react-refresh/runtime.js");

var _jsxFileName = "/app/frontend/src/components/pricehound/HeroSpotlight.jsx",
  _s = __webpack_require__.$Refresh$.signature(),
  _s2 = __webpack_require__.$Refresh$.signature();








const TiltPod = () => {
  _s();
  const mx = (0,framer_motion__WEBPACK_IMPORTED_MODULE_1__.useMotionValue)(0);
  const my = (0,framer_motion__WEBPACK_IMPORTED_MODULE_1__.useMotionValue)(0);
  const rx = (0,framer_motion__WEBPACK_IMPORTED_MODULE_2__.useSpring)((0,framer_motion__WEBPACK_IMPORTED_MODULE_3__.useTransform)(my, [-0.5, 0.5], [10, -10]), {
    stiffness: 150,
    damping: 18
  });
  const ry = (0,framer_motion__WEBPACK_IMPORTED_MODULE_2__.useSpring)((0,framer_motion__WEBPACK_IMPORTED_MODULE_3__.useTransform)(mx, [-0.5, 0.5], [-12, 12]), {
    stiffness: 150,
    damping: 18
  });
  const ix = (0,framer_motion__WEBPACK_IMPORTED_MODULE_2__.useSpring)((0,framer_motion__WEBPACK_IMPORTED_MODULE_3__.useTransform)(mx, [-0.5, 0.5], [-18, 18]), {
    stiffness: 120,
    damping: 20
  });
  const iy = (0,framer_motion__WEBPACK_IMPORTED_MODULE_2__.useSpring)((0,framer_motion__WEBPACK_IMPORTED_MODULE_3__.useTransform)(my, [-0.5, 0.5], [-14, 14]), {
    stiffness: 120,
    damping: 20
  });
  const onMove = e => {
    const r = e.currentTarget.getBoundingClientRect();
    mx.set((e.clientX - r.left) / r.width - 0.5);
    my.set((e.clientY - r.top) / r.height - 0.5);
  };
  const reset = () => {
    mx.set(0);
    my.set(0);
  };
  return /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("div", {
    style: {
      perspective: 1200
    },
    onMouseMove: onMove,
    onMouseLeave: reset,
    className: "relative",
    "x-file-name": "HeroSpotlight",
    "x-line-number": "24",
    "x-column": "4",
    "x-component": "div",
    "x-id": "HeroSpotlight_24_4",
    "x-dynamic": "false",
    children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)(framer_motion__WEBPACK_IMPORTED_MODULE_0__.motion.div, {
      style: {
        rotateX: rx,
        rotateY: ry,
        transformStyle: "preserve-3d"
      },
      className: "relative aspect-square overflow-hidden rounded-2xl bg-white",
      "data-testid": "hero-product-pod",
      "x-file-name": "HeroSpotlight",
      "x-line-number": "25",
      "x-column": "6",
      "x-component": "div",
      "x-id": "HeroSpotlight_25_6",
      "x-dynamic": "false",
      children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("div", {
        className: "absolute inset-x-10 bottom-10 h-10 rounded-[50%] bg-emerald-400/10 blur-2xl",
        "x-file-name": "HeroSpotlight",
        "x-line-number": "26",
        "x-column": "8",
        "x-component": "div",
        "x-id": "HeroSpotlight_26_8",
        "x-dynamic": "false"
      }, void 0, false, {
        fileName: _jsxFileName,
        lineNumber: 26,
        columnNumber: 9
      }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)(framer_motion__WEBPACK_IMPORTED_MODULE_0__.motion.img, {
        src: _data__WEBPACK_IMPORTED_MODULE_6__.HERO.image,
        alt: _data__WEBPACK_IMPORTED_MODULE_6__.HERO.full,
        style: {
          x: ix,
          y: iy,
          translateZ: 60
        },
        initial: {
          scale: 1.25,
          opacity: 0
        },
        animate: {
          scale: 1,
          opacity: 1
        },
        transition: {
          duration: 1.6,
          ease: [0.22, 1, 0.36, 1],
          delay: 0.9
        },
        className: "relative h-full w-full object-contain p-6 mix-blend-multiply",
        "x-file-name": "HeroSpotlight",
        "x-line-number": "27",
        "x-column": "8",
        "x-component": "img",
        "x-id": "HeroSpotlight_27_8",
        "x-dynamic": "false"
      }, void 0, false, {
        fileName: _jsxFileName,
        lineNumber: 27,
        columnNumber: 9
      }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("div", {
        className: "absolute left-4 top-4 flex items-center gap-1.5 rounded-full bg-[#0A0B0E] px-3 py-1.5 text-[11px] font-semibold uppercase tracking-[0.14em] text-white",
        "x-file-name": "HeroSpotlight",
        "x-line-number": "36",
        "x-column": "8",
        "x-component": "div",
        "x-id": "HeroSpotlight_36_8",
        "x-dynamic": "false",
        children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)(lucide_react__WEBPACK_IMPORTED_MODULE_5__["default"], {
          className: "h-3.5 w-3.5 text-emerald-400",
          "x-file-name": "HeroSpotlight",
          "x-line-number": "37",
          "x-column": "10",
          "x-component": "TrendingDown",
          "x-id": "HeroSpotlight_37_10",
          "x-dynamic": "false"
        }, void 0, false, {
          fileName: _jsxFileName,
          lineNumber: 37,
          columnNumber: 11
        }, undefined), " 90-day low"]
      }, void 0, true, {
        fileName: _jsxFileName,
        lineNumber: 36,
        columnNumber: 9
      }, undefined)]
    }, void 0, true, {
      fileName: _jsxFileName,
      lineNumber: 25,
      columnNumber: 7
    }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("div", {
      className: "absolute -bottom-5 -right-3 z-10 sm:-right-5",
      style: {
        transform: "rotate(-6deg)"
      },
      "x-file-name": "HeroSpotlight",
      "x-line-number": "40",
      "x-column": "6",
      "x-component": "div",
      "x-id": "HeroSpotlight_40_6",
      "x-dynamic": "false",
      children: /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)(_atoms__WEBPACK_IMPORTED_MODULE_7__.SavingsBadge, {
        pct: 42,
        size: "xl",
        testId: "hero-discount-badge",
        "x-file-name": "HeroSpotlight",
        "x-line-number": "41",
        "x-column": "8",
        "x-component": "SavingsBadge",
        "x-id": "HeroSpotlight_41_8",
        "x-dynamic": "true"
      }, void 0, false, {
        fileName: _jsxFileName,
        lineNumber: 41,
        columnNumber: 9
      }, undefined)
    }, void 0, false, {
      fileName: _jsxFileName,
      lineNumber: 40,
      columnNumber: 7
    }, undefined)]
  }, void 0, true, {
    fileName: _jsxFileName,
    lineNumber: 24,
    columnNumber: 5
  }, undefined);
};
_s(TiltPod, "hxZuYVo7I/VF5n2IQvaNyy1GJhw=", false, function () {
  return [framer_motion__WEBPACK_IMPORTED_MODULE_1__.useMotionValue, framer_motion__WEBPACK_IMPORTED_MODULE_1__.useMotionValue, framer_motion__WEBPACK_IMPORTED_MODULE_2__.useSpring, framer_motion__WEBPACK_IMPORTED_MODULE_3__.useTransform, framer_motion__WEBPACK_IMPORTED_MODULE_2__.useSpring, framer_motion__WEBPACK_IMPORTED_MODULE_3__.useTransform, framer_motion__WEBPACK_IMPORTED_MODULE_2__.useSpring, framer_motion__WEBPACK_IMPORTED_MODULE_3__.useTransform, framer_motion__WEBPACK_IMPORTED_MODULE_2__.useSpring, framer_motion__WEBPACK_IMPORTED_MODULE_3__.useTransform];
});
_c = TiltPod;
const HeroSpotlight = () => {
  _s2();
  const {
    track,
    isTracked
  } = (0,_PriceHoundContext__WEBPACK_IMPORTED_MODULE_10__.usePH)();
  const on = isTracked(_data__WEBPACK_IMPORTED_MODULE_6__.HERO.id);
  return /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("article", {
    className: "group relative h-full overflow-hidden rounded-[28px] border border-white/10 bg-[#111217]/80 p-5 backdrop-blur-md transition-colors duration-500 hover:border-white/20 sm:p-7",
    "data-testid": "hero-spotlight-card",
    "x-file-name": "HeroSpotlight",
    "x-line-number": "51",
    "x-column": "4",
    "x-component": "article",
    "x-id": "HeroSpotlight_51_4",
    "x-dynamic": "false",
    children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("div", {
      className: "pointer-events-none absolute -left-32 -top-32 h-80 w-80 rounded-full bg-emerald-500/10 blur-3xl",
      "x-file-name": "HeroSpotlight",
      "x-line-number": "52",
      "x-column": "6",
      "x-component": "div",
      "x-id": "HeroSpotlight_52_6",
      "x-dynamic": "false"
    }, void 0, false, {
      fileName: _jsxFileName,
      lineNumber: 52,
      columnNumber: 7
    }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("div", {
      className: "grid gap-8 md:grid-cols-[1.05fr_1fr] md:gap-9",
      "x-file-name": "HeroSpotlight",
      "x-line-number": "53",
      "x-column": "6",
      "x-component": "div",
      "x-id": "HeroSpotlight_53_6",
      "x-dynamic": "false",
      children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)(TiltPod, {
        "x-file-name": "HeroSpotlight",
        "x-line-number": "54",
        "x-column": "8",
        "x-component": "TiltPod",
        "x-id": "HeroSpotlight_54_8",
        "x-dynamic": "false"
      }, void 0, false, {
        fileName: _jsxFileName,
        lineNumber: 54,
        columnNumber: 9
      }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("div", {
        className: "flex flex-col",
        "x-file-name": "HeroSpotlight",
        "x-line-number": "55",
        "x-column": "8",
        "x-component": "div",
        "x-id": "HeroSpotlight_55_8",
        "x-dynamic": "false",
        children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("span", {
          className: "text-[11px] font-semibold uppercase tracking-[0.22em] text-emerald-300",
          "x-file-name": "HeroSpotlight",
          "x-line-number": "56",
          "x-column": "10",
          "x-component": "span",
          "x-id": "HeroSpotlight_56_10",
          "x-dynamic": "true",
          "x-source-type": "static-imported",
          "x-source-var": "HERO",
          "x-source-file": "./data",
          "x-source-file-abs": "/app/frontend/src/components/pricehound/data.js",
          "x-source-line": "62",
          "x-source-path": "category",
          "x-source-editable": "true",
          children: ["Drop of the day \xB7 ", /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("span", {
            "data-ve-dynamic": "true",
            "x-excluded": "true",
            style: {
              display: "contents"
            },
            "x-file-name": "HeroSpotlight",
            "x-line-number": "56",
            "x-column": "10",
            "x-component": "span",
            "x-id": "HeroSpotlight_56_10_expr1",
            "x-dynamic": "true",
            "x-source-type": "static-imported",
            "x-source-var": "HERO",
            "x-source-file": "./data",
            "x-source-file-abs": "/app/frontend/src/components/pricehound/data.js",
            "x-source-line": "62",
            "x-source-path": "category",
            "x-source-editable": "true",
            children: _data__WEBPACK_IMPORTED_MODULE_6__.HERO.category
          }, void 0, false)]
        }, void 0, true, {
          fileName: _jsxFileName,
          lineNumber: 56,
          columnNumber: 11
        }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("h2", {
          className: "mt-3 font-display text-3xl font-bold leading-[1.02] tracking-tight text-white sm:text-4xl",
          "x-file-name": "HeroSpotlight",
          "x-line-number": "57",
          "x-column": "10",
          "x-component": "h2",
          "x-id": "HeroSpotlight_57_10",
          "x-dynamic": "true",
          "x-source-type": "static-imported",
          "x-source-var": "HERO",
          "x-source-file": "./data",
          "x-source-file-abs": "/app/frontend/src/components/pricehound/data.js",
          "x-source-line": "62",
          "x-source-path": "brand",
          "x-source-editable": "true",
          children: [_data__WEBPACK_IMPORTED_MODULE_6__.HERO.brand, " ", /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("span", {
            className: "font-serif font-normal italic",
            "x-file-name": "HeroSpotlight",
            "x-line-number": "58",
            "x-column": "25",
            "x-component": "span",
            "x-id": "HeroSpotlight_58_25",
            "x-dynamic": "true",
            "x-source-type": "static-imported",
            "x-source-var": "HERO",
            "x-source-file": "./data",
            "x-source-file-abs": "/app/frontend/src/components/pricehound/data.js",
            "x-source-line": "62",
            "x-source-path": "name",
            "x-source-editable": "true",
            children: _data__WEBPACK_IMPORTED_MODULE_6__.HERO.name
          }, void 0, false, {
            fileName: _jsxFileName,
            lineNumber: 58,
            columnNumber: 26
          }, undefined)]
        }, void 0, true, {
          fileName: _jsxFileName,
          lineNumber: 57,
          columnNumber: 11
        }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("div", {
          className: "mt-6 flex items-end gap-3",
          "x-file-name": "HeroSpotlight",
          "x-line-number": "60",
          "x-column": "10",
          "x-component": "div",
          "x-id": "HeroSpotlight_60_10",
          "x-dynamic": "false",
          children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)(_atoms__WEBPACK_IMPORTED_MODULE_7__.Price, {
            usd: _data__WEBPACK_IMPORTED_MODULE_6__.HERO.price,
            className: "font-display text-5xl font-extrabold tracking-tight text-white sm:text-6xl",
            testId: "hero-current-price",
            "x-file-name": "HeroSpotlight",
            "x-line-number": "61",
            "x-column": "12",
            "x-component": "Price",
            "x-id": "HeroSpotlight_61_12",
            "x-dynamic": "true"
          }, void 0, false, {
            fileName: _jsxFileName,
            lineNumber: 61,
            columnNumber: 13
          }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)(_atoms__WEBPACK_IMPORTED_MODULE_7__.Price, {
            usd: _data__WEBPACK_IMPORTED_MODULE_6__.HERO.msrp,
            className: "mb-2 text-lg text-slate-500 line-through decoration-slate-500/60",
            "x-file-name": "HeroSpotlight",
            "x-line-number": "62",
            "x-column": "12",
            "x-component": "Price",
            "x-id": "HeroSpotlight_62_12",
            "x-dynamic": "true"
          }, void 0, false, {
            fileName: _jsxFileName,
            lineNumber: 62,
            columnNumber: 13
          }, undefined)]
        }, void 0, true, {
          fileName: _jsxFileName,
          lineNumber: 60,
          columnNumber: 11
        }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("div", {
          className: "mt-4 grid grid-cols-2 gap-3 text-sm",
          "x-file-name": "HeroSpotlight",
          "x-line-number": "64",
          "x-column": "10",
          "x-component": "div",
          "x-id": "HeroSpotlight_64_10",
          "x-dynamic": "false",
          children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("div", {
            className: "rounded-2xl border border-emerald-400/20 bg-emerald-400/[0.06] px-4 py-3",
            "x-file-name": "HeroSpotlight",
            "x-line-number": "65",
            "x-column": "12",
            "x-component": "div",
            "x-id": "HeroSpotlight_65_12",
            "x-dynamic": "false",
            children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("span", {
              className: "block text-[11px] uppercase tracking-[0.16em] text-emerald-300/80",
              "x-file-name": "HeroSpotlight",
              "x-line-number": "66",
              "x-column": "14",
              "x-component": "span",
              "x-id": "HeroSpotlight_66_14",
              "x-dynamic": "false",
              children: "90-day low"
            }, void 0, false, {
              fileName: _jsxFileName,
              lineNumber: 66,
              columnNumber: 15
            }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)(_atoms__WEBPACK_IMPORTED_MODULE_7__.Price, {
              usd: _data__WEBPACK_IMPORTED_MODULE_6__.HERO.low90,
              className: "mt-1 font-display text-lg font-bold text-emerald-300",
              testId: "hero-low-90",
              "x-file-name": "HeroSpotlight",
              "x-line-number": "67",
              "x-column": "14",
              "x-component": "Price",
              "x-id": "HeroSpotlight_67_14",
              "x-dynamic": "true"
            }, void 0, false, {
              fileName: _jsxFileName,
              lineNumber: 67,
              columnNumber: 15
            }, undefined)]
          }, void 0, true, {
            fileName: _jsxFileName,
            lineNumber: 65,
            columnNumber: 13
          }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("div", {
            className: "rounded-2xl border border-white/10 bg-white/[0.03] px-4 py-3",
            "x-file-name": "HeroSpotlight",
            "x-line-number": "69",
            "x-column": "12",
            "x-component": "div",
            "x-id": "HeroSpotlight_69_12",
            "x-dynamic": "false",
            children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("span", {
              className: "block text-[11px] uppercase tracking-[0.16em] text-slate-400",
              "x-file-name": "HeroSpotlight",
              "x-line-number": "70",
              "x-column": "14",
              "x-component": "span",
              "x-id": "HeroSpotlight_70_14",
              "x-dynamic": "false",
              children: "90-day avg"
            }, void 0, false, {
              fileName: _jsxFileName,
              lineNumber: 70,
              columnNumber: 15
            }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)(_atoms__WEBPACK_IMPORTED_MODULE_7__.Price, {
              usd: _data__WEBPACK_IMPORTED_MODULE_6__.HERO.avg90,
              className: "mt-1 font-display text-lg font-bold text-white",
              "x-file-name": "HeroSpotlight",
              "x-line-number": "71",
              "x-column": "14",
              "x-component": "Price",
              "x-id": "HeroSpotlight_71_14",
              "x-dynamic": "true"
            }, void 0, false, {
              fileName: _jsxFileName,
              lineNumber: 71,
              columnNumber: 15
            }, undefined)]
          }, void 0, true, {
            fileName: _jsxFileName,
            lineNumber: 69,
            columnNumber: 13
          }, undefined)]
        }, void 0, true, {
          fileName: _jsxFileName,
          lineNumber: 64,
          columnNumber: 11
        }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("div", {
          className: "mt-auto pt-6",
          "x-file-name": "HeroSpotlight",
          "x-line-number": "74",
          "x-column": "10",
          "x-component": "div",
          "x-id": "HeroSpotlight_74_10",
          "x-dynamic": "false",
          children: /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)(framer_motion__WEBPACK_IMPORTED_MODULE_0__.motion.button, {
            whileTap: {
              scale: 0.96
            },
            onClick: () => track({
              id: _data__WEBPACK_IMPORTED_MODULE_6__.HERO.id,
              name: _data__WEBPACK_IMPORTED_MODULE_6__.HERO.full,
              price: _data__WEBPACK_IMPORTED_MODULE_6__.HERO.price,
              image: _data__WEBPACK_IMPORTED_MODULE_6__.HERO.image,
              store: "Amazon"
            }),
            className: `flex w-full items-center justify-center gap-2 rounded-full px-5 py-3.5 text-sm font-semibold transition-colors duration-300 ${on ? "bg-emerald-400/15 text-emerald-300 ring-1 ring-emerald-400/40" : "bg-emerald-400 text-[#04140D] hover:bg-emerald-300"}`,
            "data-testid": "hero-track-btn",
            "x-file-name": "HeroSpotlight",
            "x-line-number": "75",
            "x-column": "12",
            "x-component": "button",
            "x-id": "HeroSpotlight_75_12",
            "x-dynamic": "true",
            "x-source-type": "computed",
            "x-source-editable": "false",
            children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)(lucide_react__WEBPACK_IMPORTED_MODULE_4__["default"], {
              className: "h-4 w-4",
              "x-file-name": "HeroSpotlight",
              "x-line-number": "81",
              "x-column": "14",
              "x-component": "Bell",
              "x-id": "HeroSpotlight_81_14",
              "x-dynamic": "false"
            }, void 0, false, {
              fileName: _jsxFileName,
              lineNumber: 81,
              columnNumber: 15
            }, undefined), " ", on ? "Tracking this drop" : "Track this drop"]
          }, void 0, true, {
            fileName: _jsxFileName,
            lineNumber: 75,
            columnNumber: 13
          }, undefined)
        }, void 0, false, {
          fileName: _jsxFileName,
          lineNumber: 74,
          columnNumber: 11
        }, undefined)]
      }, void 0, true, {
        fileName: _jsxFileName,
        lineNumber: 55,
        columnNumber: 9
      }, undefined)]
    }, void 0, true, {
      fileName: _jsxFileName,
      lineNumber: 53,
      columnNumber: 7
    }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("div", {
      className: "mt-9 grid gap-6 border-t border-white/[0.07] pt-6 md:grid-cols-[1.4fr_1fr]",
      "x-file-name": "HeroSpotlight",
      "x-line-number": "86",
      "x-column": "6",
      "x-component": "div",
      "x-id": "HeroSpotlight_86_6",
      "x-dynamic": "false",
      children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)(_PriceChart__WEBPACK_IMPORTED_MODULE_8__.PriceChart, {
        data: _data__WEBPACK_IMPORTED_MODULE_6__.HERO.history,
        "x-file-name": "HeroSpotlight",
        "x-line-number": "87",
        "x-column": "8",
        "x-component": "PriceChart",
        "x-id": "HeroSpotlight_87_8",
        "x-dynamic": "true"
      }, void 0, false, {
        fileName: _jsxFileName,
        lineNumber: 87,
        columnNumber: 9
      }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)(_StoreChips__WEBPACK_IMPORTED_MODULE_9__.StoreChips, {
        stores: _data__WEBPACK_IMPORTED_MODULE_6__.HERO.stores,
        "x-file-name": "HeroSpotlight",
        "x-line-number": "88",
        "x-column": "8",
        "x-component": "StoreChips",
        "x-id": "HeroSpotlight_88_8",
        "x-dynamic": "true"
      }, void 0, false, {
        fileName: _jsxFileName,
        lineNumber: 88,
        columnNumber: 9
      }, undefined)]
    }, void 0, true, {
      fileName: _jsxFileName,
      lineNumber: 86,
      columnNumber: 7
    }, undefined)]
  }, void 0, true, {
    fileName: _jsxFileName,
    lineNumber: 51,
    columnNumber: 5
  }, undefined);
};
_s2(HeroSpotlight, "AzlTjAbDn2c5VYFBojwwurvlk6E=", false, function () {
  return [_PriceHoundContext__WEBPACK_IMPORTED_MODULE_10__.usePH];
});
_c2 = HeroSpotlight;
var _c, _c2;
__webpack_require__.$Refresh$.register(_c, "TiltPod");
__webpack_require__.$Refresh$.register(_c2, "HeroSpotlight");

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
