components/pricehound/PriceHound.jsx"
/*!**************************************************!*\
  !*** ./src/components/pricehound/PriceHound.jsx ***!
  \**************************************************/
(module, __webpack_exports__, __webpack_require__) {

"use strict";
__webpack_require__.r(__webpack_exports__);
/* harmony export */ __webpack_require__.d(__webpack_exports__, {
/* harmony export */   "default": () => (/* binding */ PriceHound)
/* harmony export */ });
/* harmony import */ var framer_motion__WEBPACK_IMPORTED_MODULE_0__ = __webpack_require__(/*! framer-motion */ "./node_modules/framer-motion/dist/es/components/AnimatePresence/index.mjs");
/* harmony import */ var framer_motion__WEBPACK_IMPORTED_MODULE_1__ = __webpack_require__(/*! framer-motion */ "./node_modules/framer-motion/dist/es/render/components/motion/proxy.mjs");
/* harmony import */ var react__WEBPACK_IMPORTED_MODULE_2__ = __webpack_require__(/*! react */ "./node_modules/react/index.js");
/* harmony import */ var react__WEBPACK_IMPORTED_MODULE_2___default = /*#__PURE__*/__webpack_require__.n(react__WEBPACK_IMPORTED_MODULE_2__);
/* harmony import */ var sonner__WEBPACK_IMPORTED_MODULE_3__ = __webpack_require__(/*! sonner */ "./node_modules/sonner/dist/index.mjs");
/* harmony import */ var _PriceHoundContext__WEBPACK_IMPORTED_MODULE_4__ = __webpack_require__(/*! ./PriceHoundContext */ "./src/components/pricehound/PriceHoundContext.jsx");
/* harmony import */ var _useLenis__WEBPACK_IMPORTED_MODULE_5__ = __webpack_require__(/*! ./useLenis */ "./src/components/pricehound/useLenis.js");
/* harmony import */ var _Nav__WEBPACK_IMPORTED_MODULE_6__ = __webpack_require__(/*! ./Nav */ "./src/components/pricehound/Nav.jsx");
/* harmony import */ var _Hero__WEBPACK_IMPORTED_MODULE_7__ = __webpack_require__(/*! ./Hero */ "./src/components/pricehound/Hero.jsx");
/* harmony import */ var _Marquee__WEBPACK_IMPORTED_MODULE_8__ = __webpack_require__(/*! ./Marquee */ "./src/components/pricehound/Marquee.jsx");
/* harmony import */ var _SearchDiscovery__WEBPACK_IMPORTED_MODULE_9__ = __webpack_require__(/*! ./SearchDiscovery */ "./src/components/pricehound/SearchDiscovery.jsx");
/* harmony import */ var _BentoCatalog__WEBPACK_IMPORTED_MODULE_10__ = __webpack_require__(/*! ./BentoCatalog */ "./src/components/pricehound/BentoCatalog.jsx");
/* harmony import */ var _TrackProductDialog__WEBPACK_IMPORTED_MODULE_11__ = __webpack_require__(/*! ./TrackProductDialog */ "./src/components/pricehound/TrackProductDialog.jsx");
/* harmony import */ var _SettingsView__WEBPACK_IMPORTED_MODULE_12__ = __webpack_require__(/*! ./SettingsView */ "./src/components/pricehound/SettingsView.jsx");
/* harmony import */ var _Footer__WEBPACK_IMPORTED_MODULE_13__ = __webpack_require__(/*! ./Footer */ "./src/components/pricehound/Footer.jsx");
/* harmony import */ var _data__WEBPACK_IMPORTED_MODULE_14__ = __webpack_require__(/*! ./data */ "./src/components/pricehound/data.js");
/* harmony import */ var react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_15__ = __webpack_require__(/*! react/jsx-dev-runtime */ "./node_modules/react/jsx-dev-runtime.js");
/* provided dependency */ var __react_refresh_utils__ = __webpack_require__(/*! ./node_modules/@pmmmwh/react-refresh-webpack-plugin/lib/runtime/RefreshUtils.js */ "./node_modules/@pmmmwh/react-refresh-webpack-plugin/lib/runtime/RefreshUtils.js");
__webpack_require__.$Refresh$.runtime = __webpack_require__(/*! ./node_modules/react-refresh/runtime.js */ "./node_modules/react-refresh/runtime.js");

var _jsxFileName = "/app/frontend/src/components/pricehound/PriceHound.jsx",
  _s = __webpack_require__.$Refresh$.signature(),
  _s2 = __webpack_require__.$Refresh$.signature();















const Catalog = () => {
  _s();
  const [query, setQuery] = (0,react__WEBPACK_IMPORTED_MODULE_2__.useState)("");
  const [filter, setFilter] = (0,react__WEBPACK_IMPORTED_MODULE_2__.useState)("all");
  const products = (0,react__WEBPACK_IMPORTED_MODULE_2__.useMemo)(() => (0,_data__WEBPACK_IMPORTED_MODULE_14__.applyFilter)(_data__WEBPACK_IMPORTED_MODULE_14__.PRODUCTS, filter, query), [filter, query]);
  return /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_15__.jsxDEV)(react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_15__.Fragment, {
    children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_15__.jsxDEV)(_Hero__WEBPACK_IMPORTED_MODULE_7__.Hero, {
      "x-file-name": "PriceHound",
      "x-line-number": "22",
      "x-column": "6",
      "x-component": "Hero",
      "x-id": "PriceHound_22_6",
      "x-dynamic": "true"
    }, void 0, false, {
      fileName: _jsxFileName,
      lineNumber: 22,
      columnNumber: 7
    }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_15__.jsxDEV)(_Marquee__WEBPACK_IMPORTED_MODULE_8__.Marquee, {
      "x-file-name": "PriceHound",
      "x-line-number": "23",
      "x-column": "6",
      "x-component": "Marquee",
      "x-id": "PriceHound_23_6",
      "x-dynamic": "false"
    }, void 0, false, {
      fileName: _jsxFileName,
      lineNumber: 23,
      columnNumber: 7
    }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_15__.jsxDEV)(_SearchDiscovery__WEBPACK_IMPORTED_MODULE_9__.SearchDiscovery, {
      query: query,
      setQuery: setQuery,
      filter: filter,
      setFilter: setFilter,
      count: products.length,
      "x-file-name": "PriceHound",
      "x-line-number": "24",
      "x-column": "6",
      "x-component": "SearchDiscovery",
      "x-id": "PriceHound_24_6",
      "x-dynamic": "true"
    }, void 0, false, {
      fileName: _jsxFileName,
      lineNumber: 24,
      columnNumber: 7
    }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_15__.jsxDEV)(_BentoCatalog__WEBPACK_IMPORTED_MODULE_10__.BentoCatalog, {
      products: products,
      "x-file-name": "PriceHound",
      "x-line-number": "25",
      "x-column": "6",
      "x-component": "BentoCatalog",
      "x-id": "PriceHound_25_6",
      "x-dynamic": "true"
    }, void 0, false, {
      fileName: _jsxFileName,
      lineNumber: 25,
      columnNumber: 7
    }, undefined)]
  }, void 0, true);
};
_s(Catalog, "mmRT9MZPTwsqN9HYkC4ZPWE4GZw=");
_c = Catalog;
const Shell = () => {
  _s2();
  (0,_useLenis__WEBPACK_IMPORTED_MODULE_5__.useLenis)();
  const [view, setView] = (0,react__WEBPACK_IMPORTED_MODULE_2__.useState)("catalog");
  const [trackOpen, setTrackOpen] = (0,react__WEBPACK_IMPORTED_MODULE_2__.useState)(false);
  const go = v => {
    setView(v);
    window.__lenis ? window.__lenis.scrollTo(0, {
      immediate: true
    }) : window.scrollTo(0, 0);
  };
  return /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_15__.jsxDEV)("div", {
    className: "relative min-h-screen bg-[#0A0B0E] font-sans text-white antialiased selection:bg-emerald-400 selection:text-black",
    "data-testid": "pricehound-app",
    "x-file-name": "PriceHound",
    "x-line-number": "39",
    "x-column": "4",
    "x-component": "div",
    "x-id": "PriceHound_39_4",
    "x-dynamic": "false",
    children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_15__.jsxDEV)("div", {
      className: "pointer-events-none fixed inset-0 z-0",
      "x-file-name": "PriceHound",
      "x-line-number": "40",
      "x-column": "6",
      "x-component": "div",
      "x-id": "PriceHound_40_6",
      "x-dynamic": "false",
      children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_15__.jsxDEV)("div", {
        className: "absolute -top-40 left-1/4 h-[520px] w-[720px] rounded-full bg-emerald-500/[0.07] blur-[120px]",
        "x-file-name": "PriceHound",
        "x-line-number": "41",
        "x-column": "8",
        "x-component": "div",
        "x-id": "PriceHound_41_8",
        "x-dynamic": "false"
      }, void 0, false, {
        fileName: _jsxFileName,
        lineNumber: 41,
        columnNumber: 9
      }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_15__.jsxDEV)("div", {
        className: "absolute right-[-10%] top-1/3 h-[420px] w-[520px] rounded-full bg-amber-500/[0.04] blur-[120px]",
        "x-file-name": "PriceHound",
        "x-line-number": "42",
        "x-column": "8",
        "x-component": "div",
        "x-id": "PriceHound_42_8",
        "x-dynamic": "false"
      }, void 0, false, {
        fileName: _jsxFileName,
        lineNumber: 42,
        columnNumber: 9
      }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_15__.jsxDEV)("div", {
        className: "ph-grain absolute inset-0 opacity-[0.05]",
        "x-file-name": "PriceHound",
        "x-line-number": "43",
        "x-column": "8",
        "x-component": "div",
        "x-id": "PriceHound_43_8",
        "x-dynamic": "false"
      }, void 0, false, {
        fileName: _jsxFileName,
        lineNumber: 43,
        columnNumber: 9
      }, undefined)]
    }, void 0, true, {
      fileName: _jsxFileName,
      lineNumber: 40,
      columnNumber: 7
    }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_15__.jsxDEV)(_Nav__WEBPACK_IMPORTED_MODULE_6__.Nav, {
      view: view,
      setView: go,
      onTrack: () => setTrackOpen(true),
      "x-file-name": "PriceHound",
      "x-line-number": "45",
      "x-column": "6",
      "x-component": "Nav",
      "x-id": "PriceHound_45_6",
      "x-dynamic": "true"
    }, void 0, false, {
      fileName: _jsxFileName,
      lineNumber: 45,
      columnNumber: 7
    }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_15__.jsxDEV)("main", {
      className: "relative z-10",
      "x-file-name": "PriceHound",
      "x-line-number": "46",
      "x-column": "6",
      "x-component": "main",
      "x-id": "PriceHound_46_6",
      "x-dynamic": "false",
      children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_15__.jsxDEV)(framer_motion__WEBPACK_IMPORTED_MODULE_0__.AnimatePresence, {
        mode: "wait",
        "x-file-name": "PriceHound",
        "x-line-number": "47",
        "x-column": "8",
        "x-component": "AnimatePresence",
        "x-id": "PriceHound_47_8",
        "x-dynamic": "false",
        children: /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_15__.jsxDEV)(framer_motion__WEBPACK_IMPORTED_MODULE_1__.motion.div, {
          initial: {
            opacity: 0
          },
          animate: {
            opacity: 1
          },
          exit: {
            opacity: 0
          },
          transition: {
            duration: 0.4
          },
          "x-file-name": "PriceHound",
          "x-line-number": "48",
          "x-column": "10",
          "x-component": "div",
          "x-id": "PriceHound_48_10",
          "x-dynamic": "true",
          "x-source-type": "computed",
          "x-source-editable": "false",
          children: view === "catalog" ? /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_15__.jsxDEV)(Catalog, {
            "x-file-name": "PriceHound",
            "x-line-number": "49",
            "x-column": "34",
            "x-component": "Catalog",
            "x-id": "PriceHound_49_34",
            "x-dynamic": "false"
          }, void 0, false, {
            fileName: _jsxFileName,
            lineNumber: 49,
            columnNumber: 35
          }, undefined) : /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_15__.jsxDEV)(_SettingsView__WEBPACK_IMPORTED_MODULE_12__["default"], {
            "x-file-name": "PriceHound",
            "x-line-number": "49",
            "x-column": "48",
            "x-component": "SettingsView",
            "x-id": "PriceHound_49_48",
            "x-dynamic": "true"
          }, void 0, false, {
            fileName: _jsxFileName,
            lineNumber: 49,
            columnNumber: 49
          }, undefined)
        }, view, false, {
          fileName: _jsxFileName,
          lineNumber: 48,
          columnNumber: 11
        }, undefined)
      }, void 0, false, {
        fileName: _jsxFileName,
        lineNumber: 47,
        columnNumber: 9
      }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_15__.jsxDEV)(_Footer__WEBPACK_IMPORTED_MODULE_13__.Footer, {
        "x-file-name": "PriceHound",
        "x-line-number": "52",
        "x-column": "8",
        "x-component": "Footer",
        "x-id": "PriceHound_52_8",
        "x-dynamic": "true"
      }, void 0, false, {
        fileName: _jsxFileName,
        lineNumber: 52,
        columnNumber: 9
      }, undefined)]
    }, void 0, true, {
      fileName: _jsxFileName,
      lineNumber: 46,
      columnNumber: 7
    }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_15__.jsxDEV)(_TrackProductDialog__WEBPACK_IMPORTED_MODULE_11__.TrackProductDialog, {
      open: trackOpen,
      onOpenChange: setTrackOpen,
      "x-file-name": "PriceHound",
      "x-line-number": "54",
      "x-column": "6",
      "x-component": "TrackProductDialog",
      "x-id": "PriceHound_54_6",
      "x-dynamic": "true",
      "x-excluded": "true"
    }, void 0, false, {
      fileName: _jsxFileName,
      lineNumber: 54,
      columnNumber: 7
    }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_15__.jsxDEV)(sonner__WEBPACK_IMPORTED_MODULE_3__.Toaster, {
      theme: "dark",
      position: "bottom-right",
      toastOptions: {
        style: {
          background: "rgba(17,18,23,0.95)",
          border: "1px solid rgba(255,255,255,0.1)",
          borderRadius: 18,
          backdropFilter: "blur(16px)"
        }
      },
      "x-file-name": "PriceHound",
      "x-line-number": "55",
      "x-column": "6",
      "x-component": "Toaster",
      "x-id": "PriceHound_55_6",
      "x-dynamic": "false"
    }, void 0, false, {
      fileName: _jsxFileName,
      lineNumber: 55,
      columnNumber: 7
    }, undefined)]
  }, void 0, true, {
    fileName: _jsxFileName,
    lineNumber: 39,
    columnNumber: 5
  }, undefined);
};
_s2(Shell, "NUZPBQ0jKiy33U0SaA6/j+KQrOg=", false, function () {
  return [_useLenis__WEBPACK_IMPORTED_MODULE_5__.useLenis];
});
_c2 = Shell;
function PriceHound() {
  return /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_15__.jsxDEV)(_PriceHoundContext__WEBPACK_IMPORTED_MODULE_4__.PriceHoundProvider, {
    "x-file-name": "PriceHound",
    "x-line-number": "62",
    "x-column": "4",
    "x-component": "PriceHoundProvider",
    "x-id": "PriceHound_62_4",
    "x-dynamic": "true",
    children: /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_15__.jsxDEV)(Shell, {
      "x-file-name": "PriceHound",
      "x-line-number": "63",
      "x-column": "6",
      "x-component": "Shell",
      "x-id": "PriceHound_63_6",
      "x-dynamic": "false"
    }, void 0, false, {
      fileName: _jsxFileName,
      lineNumber: 63,
      columnNumber: 7
    }, this)
  }, void 0, false, {
    fileName: _jsxFileName,
    lineNumber: 62,
    columnNumber: 5
  }, this);
}
_c3 = PriceHound;
var _c, _c2, _c3;
__webpack_require__.$Refresh$.register(_c, "Catalog");
__webpack_require__.$Refresh$.register(_c2, "Shell");
__webpack_require__.$Refresh$.register(_c3, "PriceHound");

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
