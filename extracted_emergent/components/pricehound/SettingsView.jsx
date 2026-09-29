components/pricehound/SettingsView.jsx"
/*!****************************************************!*\
  !*** ./src/components/pricehound/SettingsView.jsx ***!
  \****************************************************/
(module, __webpack_exports__, __webpack_require__) {

"use strict";
__webpack_require__.r(__webpack_exports__);
/* harmony export */ __webpack_require__.d(__webpack_exports__, {
/* harmony export */   "default": () => (/* binding */ SettingsView)
/* harmony export */ });
/* harmony import */ var framer_motion__WEBPACK_IMPORTED_MODULE_0__ = __webpack_require__(/*! framer-motion */ "./node_modules/framer-motion/dist/es/render/components/motion/proxy.mjs");
/* harmony import */ var lucide_react__WEBPACK_IMPORTED_MODULE_1__ = __webpack_require__(/*! lucide-react */ "./node_modules/lucide-react/dist/esm/icons/bell-ring.js");
/* harmony import */ var lucide_react__WEBPACK_IMPORTED_MODULE_2__ = __webpack_require__(/*! lucide-react */ "./node_modules/lucide-react/dist/esm/icons/download.js");
/* harmony import */ var lucide_react__WEBPACK_IMPORTED_MODULE_3__ = __webpack_require__(/*! lucide-react */ "./node_modules/lucide-react/dist/esm/icons/package.js");
/* harmony import */ var lucide_react__WEBPACK_IMPORTED_MODULE_4__ = __webpack_require__(/*! lucide-react */ "./node_modules/lucide-react/dist/esm/icons/radio.js");
/* harmony import */ var lucide_react__WEBPACK_IMPORTED_MODULE_5__ = __webpack_require__(/*! lucide-react */ "./node_modules/lucide-react/dist/esm/icons/trash-2.js");
/* harmony import */ var _ui_slider__WEBPACK_IMPORTED_MODULE_6__ = __webpack_require__(/*! ../ui/slider */ "./src/components/ui/slider.jsx");
/* harmony import */ var _ui_switch__WEBPACK_IMPORTED_MODULE_7__ = __webpack_require__(/*! ../ui/switch */ "./src/components/ui/switch.jsx");
/* harmony import */ var _data__WEBPACK_IMPORTED_MODULE_8__ = __webpack_require__(/*! ./data */ "./src/components/pricehound/data.js");
/* harmony import */ var _atoms__WEBPACK_IMPORTED_MODULE_9__ = __webpack_require__(/*! ./atoms */ "./src/components/pricehound/atoms.jsx");
/* harmony import */ var _PriceHoundContext__WEBPACK_IMPORTED_MODULE_10__ = __webpack_require__(/*! ./PriceHoundContext */ "./src/components/pricehound/PriceHoundContext.jsx");
/* harmony import */ var react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__ = __webpack_require__(/*! react/jsx-dev-runtime */ "./node_modules/react/jsx-dev-runtime.js");
/* provided dependency */ var __react_refresh_utils__ = __webpack_require__(/*! ./node_modules/@pmmmwh/react-refresh-webpack-plugin/lib/runtime/RefreshUtils.js */ "./node_modules/@pmmmwh/react-refresh-webpack-plugin/lib/runtime/RefreshUtils.js");
__webpack_require__.$Refresh$.runtime = __webpack_require__(/*! ./node_modules/react-refresh/runtime.js */ "./node_modules/react-refresh/runtime.js");

var _jsxFileName = "/app/frontend/src/components/pricehound/SettingsView.jsx",
  _s = __webpack_require__.$Refresh$.signature(),
  _s2 = __webpack_require__.$Refresh$.signature();








const Panel = ({
  title,
  children,
  className = ""
}) => /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("div", {
  className: `rounded-[28px] border border-white/10 bg-[#111217]/80 p-6 backdrop-blur-md sm:p-7 ${className}`,
  "x-file-name": "SettingsView",
  "x-line-number": "10",
  "x-column": "2",
  "x-component": "div",
  "x-id": "SettingsView_10_2",
  "x-dynamic": "false",
  children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("h3", {
    className: "font-display text-lg font-bold tracking-tight text-white",
    "x-file-name": "SettingsView",
    "x-line-number": "11",
    "x-column": "4",
    "x-component": "h3",
    "x-id": "SettingsView_11_4",
    "x-dynamic": "true",
    "x-source-type": "prop",
    "x-source-var": "title",
    "x-source-editable": "false",
    children: title
  }, void 0, false, {
    fileName: _jsxFileName,
    lineNumber: 11,
    columnNumber: 5
  }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("div", {
    className: "mt-5",
    "x-file-name": "SettingsView",
    "x-line-number": "12",
    "x-column": "4",
    "x-component": "div",
    "x-id": "SettingsView_12_4",
    "x-dynamic": "true",
    "x-source-type": "prop",
    "x-source-var": "children",
    "x-source-editable": "false",
    children: children
  }, void 0, false, {
    fileName: _jsxFileName,
    lineNumber: 12,
    columnNumber: 5
  }, undefined)]
}, void 0, true, {
  fileName: _jsxFileName,
  lineNumber: 10,
  columnNumber: 3
}, undefined);
_c = Panel;
const TrackedList = () => {
  _s();
  const {
    tracked,
    untrack,
    setTracked,
    format
  } = (0,_PriceHoundContext__WEBPACK_IMPORTED_MODULE_10__.usePH)();
  const exportJson = () => {
    const blob = new Blob([JSON.stringify(tracked, null, 2)], {
      type: "application/json"
    });
    const a = Object.assign(document.createElement("a"), {
      href: URL.createObjectURL(blob),
      download: "pricehound-tracked.json"
    });
    a.click();
  };
  return /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)(Panel, {
    title: `Tracked products · ${tracked.length}`,
    className: "lg:col-span-7 lg:row-span-2",
    "x-file-name": "SettingsView",
    "x-line-number": "24",
    "x-column": "4",
    "x-component": "Panel",
    "x-id": "SettingsView_24_4",
    "x-dynamic": "true",
    "x-source-type": "computed",
    "x-source-editable": "false",
    children: tracked.length === 0 ? /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("div", {
      className: "flex flex-col items-center gap-2 rounded-2xl border border-dashed border-white/10 py-16 text-center",
      "data-testid": "tracked-empty",
      "x-file-name": "SettingsView",
      "x-line-number": "26",
      "x-column": "8",
      "x-component": "div",
      "x-id": "SettingsView_26_8",
      "x-dynamic": "false",
      children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)(lucide_react__WEBPACK_IMPORTED_MODULE_3__["default"], {
        className: "h-7 w-7 text-slate-500",
        "x-file-name": "SettingsView",
        "x-line-number": "27",
        "x-column": "10",
        "x-component": "Package",
        "x-id": "SettingsView_27_10",
        "x-dynamic": "false"
      }, void 0, false, {
        fileName: _jsxFileName,
        lineNumber: 27,
        columnNumber: 11
      }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("p", {
        className: "text-sm text-slate-400",
        "x-file-name": "SettingsView",
        "x-line-number": "28",
        "x-column": "10",
        "x-component": "p",
        "x-id": "SettingsView_28_10",
        "x-dynamic": "false",
        children: "Nothing on the radar yet. Tap + on any drop."
      }, void 0, false, {
        fileName: _jsxFileName,
        lineNumber: 28,
        columnNumber: 11
      }, undefined)]
    }, void 0, true, {
      fileName: _jsxFileName,
      lineNumber: 26,
      columnNumber: 9
    }, undefined) : /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)(react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.Fragment, {
      children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("ul", {
        className: "flex max-h-[460px] flex-col gap-2 overflow-y-auto pr-1",
        "data-lenis-prevent": true,
        "x-file-name": "SettingsView",
        "x-line-number": "32",
        "x-column": "10",
        "x-component": "ul",
        "x-id": "SettingsView_32_10",
        "x-dynamic": "true",
        "x-source-type": "computed",
        "x-source-editable": "false",
        children: tracked.map(t => /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)(framer_motion__WEBPACK_IMPORTED_MODULE_0__.motion.li, {
          layout: true,
          className: "flex items-center gap-3 rounded-2xl border border-white/[0.06] bg-white/[0.02] p-2.5",
          "data-testid": "tracked-item",
          "x-file-name": "SettingsView",
          "x-line-number": "34",
          "x-column": "14",
          "x-component": "li",
          "x-id": "SettingsView_34_14",
          "x-dynamic": "false",
          children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("div", {
            className: "h-12 w-12 shrink-0 overflow-hidden rounded-xl bg-white p-1",
            "x-file-name": "SettingsView",
            "x-line-number": "35",
            "x-column": "16",
            "x-component": "div",
            "x-id": "SettingsView_35_16",
            "x-dynamic": "true",
            "x-source-type": "computed",
            "x-source-editable": "false",
            children: t.image ? /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("img", {
              src: t.image,
              alt: "",
              className: "h-full w-full object-contain mix-blend-multiply",
              "x-file-name": "SettingsView",
              "x-line-number": "36",
              "x-column": "29",
              "x-component": "img",
              "x-id": "SettingsView_36_29",
              "x-dynamic": "false"
            }, void 0, false, {
              fileName: _jsxFileName,
              lineNumber: 36,
              columnNumber: 30
            }, undefined) : /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)(lucide_react__WEBPACK_IMPORTED_MODULE_3__["default"], {
              className: "m-auto mt-2.5 h-6 w-6 text-slate-400",
              "x-file-name": "SettingsView",
              "x-line-number": "36",
              "x-column": "120",
              "x-component": "Package",
              "x-id": "SettingsView_36_120",
              "x-dynamic": "true",
              "x-source-type": "external",
              "x-source-var": "tracked",
              "x-source-editable": "false",
              "x-array-var": "tracked",
              "x-array-item-param": "t"
            }, void 0, false, {
              fileName: _jsxFileName,
              lineNumber: 36,
              columnNumber: 121
            }, undefined)
          }, void 0, false, {
            fileName: _jsxFileName,
            lineNumber: 35,
            columnNumber: 17
          }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("div", {
            className: "min-w-0 flex-1",
            "x-file-name": "SettingsView",
            "x-line-number": "38",
            "x-column": "16",
            "x-component": "div",
            "x-id": "SettingsView_38_16",
            "x-dynamic": "false",
            children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("p", {
              className: "truncate text-sm font-semibold text-white",
              "x-file-name": "SettingsView",
              "x-line-number": "39",
              "x-column": "18",
              "x-component": "p",
              "x-id": "SettingsView_39_18",
              "x-dynamic": "true",
              "x-source-type": "static-imported",
              "x-source-var": "tracked",
              "x-source-path": "name",
              "x-source-editable": "false",
              "x-array-var": "tracked",
              "x-array-item-param": "t",
              children: t.name
            }, void 0, false, {
              fileName: _jsxFileName,
              lineNumber: 39,
              columnNumber: 19
            }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("p", {
              className: "text-xs text-slate-400",
              "x-file-name": "SettingsView",
              "x-line-number": "40",
              "x-column": "18",
              "x-component": "p",
              "x-id": "SettingsView_40_18",
              "x-dynamic": "true",
              "x-source-type": "static-imported",
              "x-source-var": "tracked",
              "x-source-path": "store",
              "x-source-editable": "false",
              "x-array-var": "tracked",
              "x-array-item-param": "t",
              children: [t.store, t.price ? ` · ${format(t.price)}` : "", t.target ? ` · alert at ${format(t.target)}` : ""]
            }, void 0, true, {
              fileName: _jsxFileName,
              lineNumber: 40,
              columnNumber: 19
            }, undefined)]
          }, void 0, true, {
            fileName: _jsxFileName,
            lineNumber: 38,
            columnNumber: 17
          }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("button", {
            onClick: () => untrack(t.id),
            className: "rounded-full p-2 text-slate-500 transition-colors hover:bg-white/10 hover:text-white",
            "aria-label": "Remove",
            "data-testid": `tracked-remove-${t.id}`,
            "x-file-name": "SettingsView",
            "x-line-number": "42",
            "x-column": "16",
            "x-component": "button",
            "x-id": "SettingsView_42_16",
            "x-dynamic": "false",
            children: /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)(lucide_react__WEBPACK_IMPORTED_MODULE_5__["default"], {
              className: "h-4 w-4",
              "x-file-name": "SettingsView",
              "x-line-number": "43",
              "x-column": "18",
              "x-component": "Trash2",
              "x-id": "SettingsView_43_18",
              "x-dynamic": "true",
              "x-source-type": "external",
              "x-source-var": "tracked",
              "x-source-editable": "false",
              "x-array-var": "tracked",
              "x-array-item-param": "t"
            }, void 0, false, {
              fileName: _jsxFileName,
              lineNumber: 43,
              columnNumber: 19
            }, undefined)
          }, void 0, false, {
            fileName: _jsxFileName,
            lineNumber: 42,
            columnNumber: 17
          }, undefined)]
        }, t.id, true, {
          fileName: _jsxFileName,
          lineNumber: 34,
          columnNumber: 15
        }, undefined))
      }, void 0, false, {
        fileName: _jsxFileName,
        lineNumber: 32,
        columnNumber: 11
      }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("div", {
        className: "mt-4 flex gap-2",
        "x-file-name": "SettingsView",
        "x-line-number": "48",
        "x-column": "10",
        "x-component": "div",
        "x-id": "SettingsView_48_10",
        "x-dynamic": "false",
        children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("button", {
          onClick: exportJson,
          className: "flex items-center gap-2 rounded-full bg-white px-4 py-2 text-sm font-semibold text-[#0A0B0E] hover:bg-emerald-300",
          "data-testid": "tracked-export-btn",
          "x-file-name": "SettingsView",
          "x-line-number": "49",
          "x-column": "12",
          "x-component": "button",
          "x-id": "SettingsView_49_12",
          "x-dynamic": "false",
          children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)(lucide_react__WEBPACK_IMPORTED_MODULE_2__["default"], {
            className: "h-4 w-4",
            "x-file-name": "SettingsView",
            "x-line-number": "49",
            "x-column": "200",
            "x-component": "Download",
            "x-id": "SettingsView_49_200",
            "x-dynamic": "false"
          }, void 0, false, {
            fileName: _jsxFileName,
            lineNumber: 49,
            columnNumber: 201
          }, undefined), " Export"]
        }, void 0, true, {
          fileName: _jsxFileName,
          lineNumber: 49,
          columnNumber: 13
        }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("button", {
          onClick: () => setTracked([]),
          className: "rounded-full border border-white/10 px-4 py-2 text-sm text-slate-300 hover:border-white/30 hover:text-white",
          "data-testid": "tracked-clear-btn",
          "x-file-name": "SettingsView",
          "x-line-number": "50",
          "x-column": "12",
          "x-component": "button",
          "x-id": "SettingsView_50_12",
          "x-dynamic": "false",
          children: "Clear all"
        }, void 0, false, {
          fileName: _jsxFileName,
          lineNumber: 50,
          columnNumber: 13
        }, undefined)]
      }, void 0, true, {
        fileName: _jsxFileName,
        lineNumber: 48,
        columnNumber: 11
      }, undefined)]
    }, void 0, true)
  }, void 0, false, {
    fileName: _jsxFileName,
    lineNumber: 24,
    columnNumber: 5
  }, undefined);
};
_s(TrackedList, "yEE0yxEG3oV1gRIOuwcsVxqOduE=", false, function () {
  return [_PriceHoundContext__WEBPACK_IMPORTED_MODULE_10__.usePH];
});
_c2 = TrackedList;
function SettingsView() {
  _s2();
  const {
    currency,
    setCurrency,
    rates,
    ratesMeta,
    settings,
    setSettings
  } = (0,_PriceHoundContext__WEBPACK_IMPORTED_MODULE_10__.usePH)();
  return /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("section", {
    className: "mx-auto max-w-[1400px] px-5 pb-24 pt-36 sm:px-8 sm:pt-44",
    "data-testid": "settings-container",
    "x-file-name": "SettingsView",
    "x-line-number": "61",
    "x-column": "4",
    "x-component": "section",
    "x-id": "SettingsView_61_4",
    "x-dynamic": "false",
    children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)(_atoms__WEBPACK_IMPORTED_MODULE_9__.Reveal, {
      "x-file-name": "SettingsView",
      "x-line-number": "62",
      "x-column": "6",
      "x-component": "Reveal",
      "x-id": "SettingsView_62_6",
      "x-dynamic": "true",
      children: /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("h1", {
        className: "font-display text-5xl font-extrabold tracking-[-0.04em] text-white sm:text-7xl",
        "x-file-name": "SettingsView",
        "x-line-number": "63",
        "x-column": "8",
        "x-component": "h1",
        "x-id": "SettingsView_63_8",
        "x-dynamic": "false",
        children: ["Your ", /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("span", {
          className: "font-serif font-normal italic text-emerald-300",
          "x-file-name": "SettingsView",
          "x-line-number": "64",
          "x-column": "15",
          "x-component": "span",
          "x-id": "SettingsView_64_15",
          "x-dynamic": "false",
          children: "hound"
        }, void 0, false, {
          fileName: _jsxFileName,
          lineNumber: 64,
          columnNumber: 16
        }, this), ", your rules."]
      }, void 0, true, {
        fileName: _jsxFileName,
        lineNumber: 63,
        columnNumber: 9
      }, this)
    }, void 0, false, {
      fileName: _jsxFileName,
      lineNumber: 62,
      columnNumber: 7
    }, this), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)(_atoms__WEBPACK_IMPORTED_MODULE_9__.Reveal, {
      delay: 0.1,
      className: "mt-14 grid gap-5 lg:grid-cols-12",
      "x-file-name": "SettingsView",
      "x-line-number": "67",
      "x-column": "6",
      "x-component": "Reveal",
      "x-id": "SettingsView_67_6",
      "x-dynamic": "true",
      children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)(TrackedList, {
        "x-file-name": "SettingsView",
        "x-line-number": "68",
        "x-column": "8",
        "x-component": "TrackedList",
        "x-id": "SettingsView_68_8",
        "x-dynamic": "false"
      }, void 0, false, {
        fileName: _jsxFileName,
        lineNumber: 68,
        columnNumber: 9
      }, this), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)(Panel, {
        title: "Display currency",
        className: "lg:col-span-5",
        "x-file-name": "SettingsView",
        "x-line-number": "69",
        "x-column": "8",
        "x-component": "Panel",
        "x-id": "SettingsView_69_8",
        "x-dynamic": "false",
        children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("div", {
          className: "grid grid-cols-5 gap-2",
          "x-file-name": "SettingsView",
          "x-line-number": "70",
          "x-column": "10",
          "x-component": "div",
          "x-id": "SettingsView_70_10",
          "x-dynamic": "true",
          "x-source-type": "computed",
          "x-source-editable": "false",
          children: _data__WEBPACK_IMPORTED_MODULE_8__.CURRENCIES.map(c => /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("button", {
            onClick: () => setCurrency(c.code),
            className: `rounded-2xl border py-3 text-center transition-colors ${currency === c.code ? "border-emerald-400/60 bg-emerald-400/10 text-emerald-300" : "border-white/10 text-slate-300 hover:border-white/25"}`,
            "data-testid": `settings-currency-${c.code.toLowerCase()}`,
            "x-file-name": "SettingsView",
            "x-line-number": "72",
            "x-column": "14",
            "x-component": "button",
            "x-id": "SettingsView_72_14",
            "x-dynamic": "false",
            children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("span", {
              className: "block font-display text-lg font-bold",
              "x-file-name": "SettingsView",
              "x-line-number": "73",
              "x-column": "16",
              "x-component": "span",
              "x-id": "SettingsView_73_16",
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
              lineNumber: 73,
              columnNumber: 17
            }, this), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("span", {
              className: "text-[11px]",
              "x-file-name": "SettingsView",
              "x-line-number": "74",
              "x-column": "16",
              "x-component": "span",
              "x-id": "SettingsView_74_16",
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
              lineNumber: 74,
              columnNumber: 17
            }, this)]
          }, c.code, true, {
            fileName: _jsxFileName,
            lineNumber: 72,
            columnNumber: 15
          }, this))
        }, void 0, false, {
          fileName: _jsxFileName,
          lineNumber: 70,
          columnNumber: 11
        }, this), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("p", {
          className: "mt-4 flex items-center gap-2 text-xs text-slate-400",
          "data-testid": "settings-rates-status",
          "x-file-name": "SettingsView",
          "x-line-number": "78",
          "x-column": "10",
          "x-component": "p",
          "x-id": "SettingsView_78_10",
          "x-dynamic": "true",
          "x-source-type": "computed",
          "x-source-editable": "false",
          children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("span", {
            className: `h-1.5 w-1.5 rounded-full ${ratesMeta.live ? "bg-emerald-400" : "bg-amber-400"}`,
            "x-file-name": "SettingsView",
            "x-line-number": "79",
            "x-column": "12",
            "x-component": "span",
            "x-id": "SettingsView_79_12",
            "x-dynamic": "false"
          }, void 0, false, {
            fileName: _jsxFileName,
            lineNumber: 79,
            columnNumber: 13
          }, this), ratesMeta.live ? `Live rates · 1 USD = ${rates[currency].toFixed(currency === "JPY" || currency === "INR" ? 2 : 4)} ${currency}` : "Using cached reference rates"]
        }, void 0, true, {
          fileName: _jsxFileName,
          lineNumber: 78,
          columnNumber: 11
        }, this)]
      }, void 0, true, {
        fileName: _jsxFileName,
        lineNumber: 69,
        columnNumber: 9
      }, this), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)(Panel, {
        title: "Stream & alerts",
        className: "lg:col-span-5",
        "x-file-name": "SettingsView",
        "x-line-number": "83",
        "x-column": "8",
        "x-component": "Panel",
        "x-id": "SettingsView_83_8",
        "x-dynamic": "false",
        children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("div", {
          className: "flex items-center justify-between text-sm",
          "x-file-name": "SettingsView",
          "x-line-number": "84",
          "x-column": "10",
          "x-component": "div",
          "x-id": "SettingsView_84_10",
          "x-dynamic": "false",
          children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("span", {
            className: "flex items-center gap-2 text-slate-300",
            "x-file-name": "SettingsView",
            "x-line-number": "85",
            "x-column": "12",
            "x-component": "span",
            "x-id": "SettingsView_85_12",
            "x-dynamic": "false",
            children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)(lucide_react__WEBPACK_IMPORTED_MODULE_4__["default"], {
              className: "h-4 w-4 text-emerald-300",
              "x-file-name": "SettingsView",
              "x-line-number": "85",
              "x-column": "69",
              "x-component": "Radio",
              "x-id": "SettingsView_85_69",
              "x-dynamic": "false"
            }, void 0, false, {
              fileName: _jsxFileName,
              lineNumber: 85,
              columnNumber: 70
            }, this), " Live stream pace"]
          }, void 0, true, {
            fileName: _jsxFileName,
            lineNumber: 85,
            columnNumber: 13
          }, this), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("span", {
            className: "font-semibold text-white",
            "data-testid": "settings-stream-speed",
            "x-file-name": "SettingsView",
            "x-line-number": "86",
            "x-column": "12",
            "x-component": "span",
            "x-id": "SettingsView_86_12",
            "x-dynamic": "true",
            "x-source-type": "unknown",
            "x-source-var": "settings",
            "x-source-path": "streamSpeed",
            "x-source-editable": "false",
            children: ["every ~", /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("span", {
              "data-ve-dynamic": "true",
              "x-excluded": "true",
              style: {
                display: "contents"
              },
              "x-file-name": "SettingsView",
              "x-line-number": "86",
              "x-column": "12",
              "x-component": "span",
              "x-id": "SettingsView_86_12_expr1",
              "x-dynamic": "true",
              "x-source-type": "unknown",
              "x-source-var": "settings",
              "x-source-path": "streamSpeed",
              "x-source-editable": "false",
              children: settings.streamSpeed
            }, void 0, false), "s"]
          }, void 0, true, {
            fileName: _jsxFileName,
            lineNumber: 86,
            columnNumber: 13
          }, this)]
        }, void 0, true, {
          fileName: _jsxFileName,
          lineNumber: 84,
          columnNumber: 11
        }, this), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)(_ui_slider__WEBPACK_IMPORTED_MODULE_6__.Slider, {
          value: [settings.streamSpeed],
          min: 2,
          max: 12,
          step: 1,
          onValueChange: v => setSettings(s => ({
            ...s,
            streamSpeed: v[0]
          })),
          className: "mt-4 [&_[role=slider]]:border-emerald-400 [&>span:first-child>span]:bg-emerald-400 [&>span:first-child]:bg-white/10",
          "data-testid": "settings-stream-slider",
          "x-file-name": "SettingsView",
          "x-line-number": "88",
          "x-column": "10",
          "x-component": "Slider",
          "x-id": "SettingsView_88_10",
          "x-dynamic": "true"
        }, void 0, false, {
          fileName: _jsxFileName,
          lineNumber: 88,
          columnNumber: 11
        }, this), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("label", {
          className: "mt-6 flex items-center justify-between rounded-2xl border border-white/10 bg-white/[0.03] px-4 py-3 text-sm",
          "x-file-name": "SettingsView",
          "x-line-number": "89",
          "x-column": "10",
          "x-component": "label",
          "x-id": "SettingsView_89_10",
          "x-dynamic": "false",
          children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)("span", {
            className: "flex items-center gap-2 text-slate-300",
            "x-file-name": "SettingsView",
            "x-line-number": "90",
            "x-column": "12",
            "x-component": "span",
            "x-id": "SettingsView_90_12",
            "x-dynamic": "false",
            children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)(lucide_react__WEBPACK_IMPORTED_MODULE_1__["default"], {
              className: "h-4 w-4 text-amber-300",
              "x-file-name": "SettingsView",
              "x-line-number": "90",
              "x-column": "69",
              "x-component": "BellRing",
              "x-id": "SettingsView_90_69",
              "x-dynamic": "false"
            }, void 0, false, {
              fileName: _jsxFileName,
              lineNumber: 90,
              columnNumber: 70
            }, this), " Price-drop alerts"]
          }, void 0, true, {
            fileName: _jsxFileName,
            lineNumber: 90,
            columnNumber: 13
          }, this), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_11__.jsxDEV)(_ui_switch__WEBPACK_IMPORTED_MODULE_7__.Switch, {
            checked: settings.alerts,
            onCheckedChange: v => setSettings(s => ({
              ...s,
              alerts: v
            })),
            className: "data-[state=checked]:bg-emerald-400",
            "data-testid": "settings-alerts-switch"
          }, void 0, false, {
            fileName: _jsxFileName,
            lineNumber: 91,
            columnNumber: 13
          }, this)]
        }, void 0, true, {
          fileName: _jsxFileName,
          lineNumber: 89,
          columnNumber: 11
        }, this)]
      }, void 0, true, {
        fileName: _jsxFileName,
        lineNumber: 83,
        columnNumber: 9
      }, this)]
    }, void 0, true, {
      fileName: _jsxFileName,
      lineNumber: 67,
      columnNumber: 7
    }, this)]
  }, void 0, true, {
    fileName: _jsxFileName,
    lineNumber: 61,
    columnNumber: 5
  }, this);
}
_s2(SettingsView, "k5aLd1aF1HHrngW8+PNw/2arfRQ=", false, function () {
  return [_PriceHoundContext__WEBPACK_IMPORTED_MODULE_10__.usePH];
});
_c3 = SettingsView;
var _c, _c2, _c3;
__webpack_require__.$Refresh$.register(_c, "Panel");
__webpack_require__.$Refresh$.register(_c2, "TrackedList");
__webpack_require__.$Refresh$.register(_c3, "SettingsView");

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
