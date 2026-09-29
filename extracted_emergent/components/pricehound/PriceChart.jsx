components/pricehound/PriceChart.jsx"
/*!**************************************************!*\
  !*** ./src/components/pricehound/PriceChart.jsx ***!
  \**************************************************/
(module, __webpack_exports__, __webpack_require__) {

"use strict";
__webpack_require__.r(__webpack_exports__);
/* harmony export */ __webpack_require__.d(__webpack_exports__, {
/* harmony export */   PriceChart: () => (/* binding */ PriceChart)
/* harmony export */ });
/* harmony import */ var framer_motion__WEBPACK_IMPORTED_MODULE_0__ = __webpack_require__(/*! framer-motion */ "./node_modules/framer-motion/dist/es/render/components/motion/proxy.mjs");
/* harmony import */ var react__WEBPACK_IMPORTED_MODULE_1__ = __webpack_require__(/*! react */ "./node_modules/react/index.js");
/* harmony import */ var react__WEBPACK_IMPORTED_MODULE_1___default = /*#__PURE__*/__webpack_require__.n(react__WEBPACK_IMPORTED_MODULE_1__);
/* harmony import */ var _PriceHoundContext__WEBPACK_IMPORTED_MODULE_2__ = __webpack_require__(/*! ./PriceHoundContext */ "./src/components/pricehound/PriceHoundContext.jsx");
/* harmony import */ var react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_3__ = __webpack_require__(/*! react/jsx-dev-runtime */ "./node_modules/react/jsx-dev-runtime.js");
/* provided dependency */ var __react_refresh_utils__ = __webpack_require__(/*! ./node_modules/@pmmmwh/react-refresh-webpack-plugin/lib/runtime/RefreshUtils.js */ "./node_modules/@pmmmwh/react-refresh-webpack-plugin/lib/runtime/RefreshUtils.js");
__webpack_require__.$Refresh$.runtime = __webpack_require__(/*! ./node_modules/react-refresh/runtime.js */ "./node_modules/react-refresh/runtime.js");

var _jsxFileName = "/app/frontend/src/components/pricehound/PriceChart.jsx",
  _s = __webpack_require__.$Refresh$.signature();




const W = 520;
const H = 150;
const RANGES = [30, 60, 90];
const PriceChart = ({
  data
}) => {
  _s();
  const {
    format
  } = (0,_PriceHoundContext__WEBPACK_IMPORTED_MODULE_2__.usePH)();
  const [range, setRange] = (0,react__WEBPACK_IMPORTED_MODULE_1__.useState)(90);
  const [hover, setHover] = (0,react__WEBPACK_IMPORTED_MODULE_1__.useState)(null);
  const pts = data.slice(-range);
  const {
    path,
    area,
    coords
  } = (0,react__WEBPACK_IMPORTED_MODULE_1__.useMemo)(() => {
    const min = Math.min(...pts) * 0.97;
    const max = Math.max(...pts) * 1.02;
    const c = pts.map((v, i) => [i / (pts.length - 1) * W, H - (v - min) / (max - min) * H]);
    const d = c.map(([x, y], i) => `${i ? "L" : "M"}${x.toFixed(1)},${y.toFixed(1)}`).join(" ");
    return {
      path: d,
      area: `${d} L${W},${H} L0,${H} Z`,
      coords: c
    };
  }, [pts]);
  const onMove = e => {
    const r = e.currentTarget.getBoundingClientRect();
    const i = Math.round((e.clientX - r.left) / r.width * (pts.length - 1));
    setHover(Math.max(0, Math.min(pts.length - 1, i)));
  };
  const hi = hover !== null && hover !== void 0 ? hover : pts.length - 1;
  const [hx, hy] = coords[hi];
  return /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_3__.jsxDEV)("div", {
    "data-testid": "hero-price-chart",
    "x-file-name": "PriceChart",
    "x-line-number": "32",
    "x-column": "4",
    "x-component": "div",
    "x-id": "PriceChart_32_4",
    "x-dynamic": "false",
    children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_3__.jsxDEV)("div", {
      className: "mb-3 flex items-center justify-between",
      "x-file-name": "PriceChart",
      "x-line-number": "33",
      "x-column": "6",
      "x-component": "div",
      "x-id": "PriceChart_33_6",
      "x-dynamic": "false",
      children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_3__.jsxDEV)("div", {
        "x-file-name": "PriceChart",
        "x-line-number": "34",
        "x-column": "8",
        "x-component": "div",
        "x-id": "PriceChart_34_8",
        "x-dynamic": "false",
        children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_3__.jsxDEV)("span", {
          className: "text-[11px] uppercase tracking-[0.18em] text-slate-400",
          "x-file-name": "PriceChart",
          "x-line-number": "35",
          "x-column": "10",
          "x-component": "span",
          "x-id": "PriceChart_35_10",
          "x-dynamic": "false",
          children: "Price trajectory"
        }, void 0, false, {
          fileName: _jsxFileName,
          lineNumber: 35,
          columnNumber: 11
        }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_3__.jsxDEV)("div", {
          className: "mt-0.5 flex items-baseline gap-2",
          "x-file-name": "PriceChart",
          "x-line-number": "36",
          "x-column": "10",
          "x-component": "div",
          "x-id": "PriceChart_36_10",
          "x-dynamic": "false",
          children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_3__.jsxDEV)("span", {
            className: "font-display text-lg font-bold text-white tabular-nums",
            "data-testid": "hero-chart-value",
            "x-file-name": "PriceChart",
            "x-line-number": "37",
            "x-column": "12",
            "x-component": "span",
            "x-id": "PriceChart_37_12",
            "x-dynamic": "true",
            "x-source-type": "computed",
            "x-source-editable": "false",
            children: format(pts[hi])
          }, void 0, false, {
            fileName: _jsxFileName,
            lineNumber: 37,
            columnNumber: 13
          }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_3__.jsxDEV)("span", {
            className: "text-xs text-slate-500",
            "x-file-name": "PriceChart",
            "x-line-number": "38",
            "x-column": "12",
            "x-component": "span",
            "x-id": "PriceChart_38_12",
            "x-dynamic": "true",
            "x-source-type": "computed",
            "x-source-editable": "false",
            children: hover === null ? "today" : `${pts.length - 1 - hi}d ago`
          }, void 0, false, {
            fileName: _jsxFileName,
            lineNumber: 38,
            columnNumber: 13
          }, undefined)]
        }, void 0, true, {
          fileName: _jsxFileName,
          lineNumber: 36,
          columnNumber: 11
        }, undefined)]
      }, void 0, true, {
        fileName: _jsxFileName,
        lineNumber: 34,
        columnNumber: 9
      }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_3__.jsxDEV)("div", {
        className: "flex rounded-full bg-white/[0.05] p-1",
        "x-file-name": "PriceChart",
        "x-line-number": "41",
        "x-column": "8",
        "x-component": "div",
        "x-id": "PriceChart_41_8",
        "x-dynamic": "true",
        "x-source-type": "computed",
        "x-source-editable": "false",
        children: RANGES.map(r => /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_3__.jsxDEV)("button", {
          onClick: () => {
            setRange(r);
            setHover(null);
          },
          className: `relative rounded-full px-3 py-1 text-xs font-semibold transition-colors ${range === r ? "text-[#0A0B0E]" : "text-slate-400 hover:text-white"}`,
          "data-testid": `chart-range-${r}`,
          "x-file-name": "PriceChart",
          "x-line-number": "43",
          "x-column": "12",
          "x-component": "button",
          "x-id": "PriceChart_43_12",
          "x-dynamic": "true",
          "x-source-type": "computed",
          "x-source-editable": "false",
          children: [range === r && /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_3__.jsxDEV)(framer_motion__WEBPACK_IMPORTED_MODULE_0__.motion.span, {
            layoutId: "range-pill",
            className: "absolute inset-0 rounded-full bg-white",
            "x-file-name": "PriceChart",
            "x-line-number": "44",
            "x-column": "30",
            "x-component": "span",
            "x-id": "PriceChart_44_30",
            "x-dynamic": "false"
          }, void 0, false, {
            fileName: _jsxFileName,
            lineNumber: 44,
            columnNumber: 31
          }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_3__.jsxDEV)("span", {
            className: "relative",
            "x-file-name": "PriceChart",
            "x-line-number": "45",
            "x-column": "14",
            "x-component": "span",
            "x-id": "PriceChart_45_14",
            "x-dynamic": "true",
            "x-source-type": "static-imported",
            "x-source-var": "RANGES",
            "x-source-file-abs": "/app/frontend/src/components/pricehound/PriceChart.jsx",
            "x-source-line": "7",
            "x-source-editable": "true",
            "x-array-var": "RANGES",
            "x-array-line": "7",
            "x-array-item-param": "r",
            children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_3__.jsxDEV)("span", {
              "data-ve-dynamic": "true",
              "x-excluded": "true",
              style: {
                display: "contents"
              },
              "x-file-name": "PriceChart",
              "x-line-number": "45",
              "x-column": "14",
              "x-component": "span",
              "x-id": "PriceChart_45_14_expr0",
              "x-dynamic": "true",
              "x-source-type": "static-imported",
              "x-source-var": "RANGES",
              "x-source-file-abs": "/app/frontend/src/components/pricehound/PriceChart.jsx",
              "x-source-line": "7",
              "x-source-editable": "true",
              "x-array-var": "RANGES",
              "x-array-line": "7",
              "x-array-item-param": "r",
              children: r
            }, void 0, false), "D"]
          }, void 0, true, {
            fileName: _jsxFileName,
            lineNumber: 45,
            columnNumber: 15
          }, undefined)]
        }, r, true, {
          fileName: _jsxFileName,
          lineNumber: 43,
          columnNumber: 13
        }, undefined))
      }, void 0, false, {
        fileName: _jsxFileName,
        lineNumber: 41,
        columnNumber: 9
      }, undefined)]
    }, void 0, true, {
      fileName: _jsxFileName,
      lineNumber: 33,
      columnNumber: 7
    }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_3__.jsxDEV)("svg", {
      viewBox: `0 0 ${W} ${H + 8}`,
      className: "h-[150px] w-full cursor-crosshair overflow-visible",
      onMouseMove: onMove,
      onMouseLeave: () => setHover(null),
      preserveAspectRatio: "none",
      "x-file-name": "PriceChart",
      "x-line-number": "50",
      "x-column": "6",
      "x-component": "svg",
      "x-id": "PriceChart_50_6",
      "x-dynamic": "true",
      "x-source-type": "computed",
      "x-source-editable": "false",
      children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_3__.jsxDEV)("defs", {
        "x-file-name": "PriceChart",
        "x-line-number": "51",
        "x-column": "8",
        "x-component": "defs",
        "x-id": "PriceChart_51_8",
        "x-dynamic": "false",
        children: /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_3__.jsxDEV)("linearGradient", {
          id: "ph-area",
          x1: "0",
          x2: "0",
          y1: "0",
          y2: "1",
          "x-file-name": "PriceChart",
          "x-line-number": "52",
          "x-column": "10",
          "x-component": "linearGradient",
          "x-id": "PriceChart_52_10",
          "x-dynamic": "false",
          children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_3__.jsxDEV)("stop", {
            offset: "0%",
            stopColor: "#10B981",
            stopOpacity: "0.35",
            "x-file-name": "PriceChart",
            "x-line-number": "53",
            "x-column": "12",
            "x-component": "stop",
            "x-id": "PriceChart_53_12",
            "x-dynamic": "false"
          }, void 0, false, {
            fileName: _jsxFileName,
            lineNumber: 53,
            columnNumber: 13
          }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_3__.jsxDEV)("stop", {
            offset: "100%",
            stopColor: "#10B981",
            stopOpacity: "0",
            "x-file-name": "PriceChart",
            "x-line-number": "54",
            "x-column": "12",
            "x-component": "stop",
            "x-id": "PriceChart_54_12",
            "x-dynamic": "false"
          }, void 0, false, {
            fileName: _jsxFileName,
            lineNumber: 54,
            columnNumber: 13
          }, undefined)]
        }, void 0, true, {
          fileName: _jsxFileName,
          lineNumber: 52,
          columnNumber: 11
        }, undefined)
      }, void 0, false, {
        fileName: _jsxFileName,
        lineNumber: 51,
        columnNumber: 9
      }, undefined), [0.25, 0.5, 0.75].map(f => /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_3__.jsxDEV)("line", {
        x1: "0",
        x2: W,
        y1: H * f,
        y2: H * f,
        stroke: "rgba(255,255,255,0.05)",
        strokeDasharray: "2 6",
        "x-file-name": "PriceChart",
        "x-line-number": "57",
        "x-column": "38",
        "x-component": "line",
        "x-id": "PriceChart_57_38",
        "x-dynamic": "false"
      }, f, false, {
        fileName: _jsxFileName,
        lineNumber: 57,
        columnNumber: 39
      }, undefined)), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_3__.jsxDEV)(framer_motion__WEBPACK_IMPORTED_MODULE_0__.motion.path, {
        d: area,
        fill: "url(#ph-area)",
        initial: {
          opacity: 0
        },
        animate: {
          opacity: 1
        },
        transition: {
          duration: 1
        },
        "x-file-name": "PriceChart",
        "x-line-number": "58",
        "x-column": "8",
        "x-component": "path",
        "x-id": "PriceChart_58_8",
        "x-dynamic": "false"
      }, `a${range}`, false, {
        fileName: _jsxFileName,
        lineNumber: 58,
        columnNumber: 9
      }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_3__.jsxDEV)(framer_motion__WEBPACK_IMPORTED_MODULE_0__.motion.path, {
        d: path,
        fill: "none",
        stroke: "#34D399",
        strokeWidth: "2.2",
        strokeLinejoin: "round",
        vectorEffect: "non-scaling-stroke",
        initial: {
          pathLength: 0
        },
        animate: {
          pathLength: 1
        },
        transition: {
          duration: 1.4,
          ease: [0.22, 1, 0.36, 1]
        },
        "x-file-name": "PriceChart",
        "x-line-number": "59",
        "x-column": "8",
        "x-component": "path",
        "x-id": "PriceChart_59_8",
        "x-dynamic": "false"
      }, `l${range}`, false, {
        fileName: _jsxFileName,
        lineNumber: 59,
        columnNumber: 9
      }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_3__.jsxDEV)("line", {
        x1: hx,
        x2: hx,
        y1: "0",
        y2: H,
        stroke: "rgba(255,255,255,0.18)",
        vectorEffect: "non-scaling-stroke",
        "x-file-name": "PriceChart",
        "x-line-number": "60",
        "x-column": "8",
        "x-component": "line",
        "x-id": "PriceChart_60_8",
        "x-dynamic": "false"
      }, void 0, false, {
        fileName: _jsxFileName,
        lineNumber: 60,
        columnNumber: 9
      }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_3__.jsxDEV)("circle", {
        cx: hx,
        cy: hy,
        r: "9",
        fill: "#10B981",
        opacity: "0.2",
        "x-file-name": "PriceChart",
        "x-line-number": "61",
        "x-column": "8",
        "x-component": "circle",
        "x-id": "PriceChart_61_8",
        "x-dynamic": "false"
      }, void 0, false, {
        fileName: _jsxFileName,
        lineNumber: 61,
        columnNumber: 9
      }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_3__.jsxDEV)("circle", {
        cx: hx,
        cy: hy,
        r: "4.5",
        fill: "#0A0B0E",
        stroke: "#34D399",
        strokeWidth: "2.5",
        vectorEffect: "non-scaling-stroke",
        "x-file-name": "PriceChart",
        "x-line-number": "62",
        "x-column": "8",
        "x-component": "circle",
        "x-id": "PriceChart_62_8",
        "x-dynamic": "false"
      }, void 0, false, {
        fileName: _jsxFileName,
        lineNumber: 62,
        columnNumber: 9
      }, undefined)]
    }, void 0, true, {
      fileName: _jsxFileName,
      lineNumber: 50,
      columnNumber: 7
    }, undefined)]
  }, void 0, true, {
    fileName: _jsxFileName,
    lineNumber: 32,
    columnNumber: 5
  }, undefined);
};
_s(PriceChart, "+Two9IXc26/YnLYavTStVhxQF8U=", false, function () {
  return [_PriceHoundContext__WEBPACK_IMPORTED_MODULE_2__.usePH];
});
_c = PriceChart;
var _c;
__webpack_require__.$Refresh$.register(_c, "PriceChart");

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
