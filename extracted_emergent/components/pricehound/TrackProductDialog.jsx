components/pricehound/TrackProductDialog.jsx"
/*!**********************************************************!*\
  !*** ./src/components/pricehound/TrackProductDialog.jsx ***!
  \**********************************************************/
(module, __webpack_exports__, __webpack_require__) {

"use strict";
__webpack_require__.r(__webpack_exports__);
/* harmony export */ __webpack_require__.d(__webpack_exports__, {
/* harmony export */   TrackProductDialog: () => (/* binding */ TrackProductDialog)
/* harmony export */ });
/* harmony import */ var react__WEBPACK_IMPORTED_MODULE_0__ = __webpack_require__(/*! react */ "./node_modules/react/index.js");
/* harmony import */ var react__WEBPACK_IMPORTED_MODULE_0___default = /*#__PURE__*/__webpack_require__.n(react__WEBPACK_IMPORTED_MODULE_0__);
/* harmony import */ var lucide_react__WEBPACK_IMPORTED_MODULE_1__ = __webpack_require__(/*! lucide-react */ "./node_modules/lucide-react/dist/esm/icons/link-2.js");
/* harmony import */ var lucide_react__WEBPACK_IMPORTED_MODULE_2__ = __webpack_require__(/*! lucide-react */ "./node_modules/lucide-react/dist/esm/icons/target.js");
/* harmony import */ var _ui_dialog__WEBPACK_IMPORTED_MODULE_3__ = __webpack_require__(/*! ../ui/dialog */ "./src/components/ui/dialog.jsx");
/* harmony import */ var _ui_switch__WEBPACK_IMPORTED_MODULE_4__ = __webpack_require__(/*! ../ui/switch */ "./src/components/ui/switch.jsx");
/* harmony import */ var _Logo__WEBPACK_IMPORTED_MODULE_5__ = __webpack_require__(/*! ./Logo */ "./src/components/pricehound/Logo.jsx");
/* harmony import */ var _PriceHoundContext__WEBPACK_IMPORTED_MODULE_6__ = __webpack_require__(/*! ./PriceHoundContext */ "./src/components/pricehound/PriceHoundContext.jsx");
/* harmony import */ var react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__ = __webpack_require__(/*! react/jsx-dev-runtime */ "./node_modules/react/jsx-dev-runtime.js");
/* provided dependency */ var __react_refresh_utils__ = __webpack_require__(/*! ./node_modules/@pmmmwh/react-refresh-webpack-plugin/lib/runtime/RefreshUtils.js */ "./node_modules/@pmmmwh/react-refresh-webpack-plugin/lib/runtime/RefreshUtils.js");
__webpack_require__.$Refresh$.runtime = __webpack_require__(/*! ./node_modules/react-refresh/runtime.js */ "./node_modules/react-refresh/runtime.js");

var _jsxFileName = "/app/frontend/src/components/pricehound/TrackProductDialog.jsx",
  _s = __webpack_require__.$Refresh$.signature();







const storeFrom = url => {
  try {
    const host = new URL(url).hostname.replace(/^www\./, "");
    return host.split(".")[0].replace(/^\w/, c => c.toUpperCase());
  } catch {
    return null;
  }
};
const TrackProductDialog = ({
  open,
  onOpenChange
}) => {
  _s();
  const {
    track,
    currency,
    rates
  } = (0,_PriceHoundContext__WEBPACK_IMPORTED_MODULE_6__.usePH)();
  const [url, setUrl] = (0,react__WEBPACK_IMPORTED_MODULE_0__.useState)("");
  const [name, setName] = (0,react__WEBPACK_IMPORTED_MODULE_0__.useState)("");
  const [target, setTarget] = (0,react__WEBPACK_IMPORTED_MODULE_0__.useState)("");
  const [notify, setNotify] = (0,react__WEBPACK_IMPORTED_MODULE_0__.useState)(true);
  const [error, setError] = (0,react__WEBPACK_IMPORTED_MODULE_0__.useState)("");
  const submit = e => {
    e.preventDefault();
    const store = storeFrom(url);
    if (!store) return setError("Paste a full product link, e.g. https://amazon.com/…");
    const usdTarget = target ? Number(target) / (rates[currency] || 1) : null;
    track({
      id: `custom-${Date.now()}`,
      name: name || `Product from ${store}`,
      url,
      store,
      target: usdTarget,
      notify
    });
    setUrl("");
    setName("");
    setTarget("");
    setError("");
    onOpenChange(false);
  };
  const field = "w-full rounded-2xl border border-white/10 bg-white/[0.04] px-4 py-3 text-sm text-white placeholder:text-slate-500 transition-colors focus:border-emerald-400/50 focus:outline-none";
  return /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)(_ui_dialog__WEBPACK_IMPORTED_MODULE_3__.Dialog, {
    open: open,
    onOpenChange: onOpenChange,
    "x-file-name": "TrackProductDialog",
    "x-line-number": "37",
    "x-column": "4",
    "x-component": "Dialog",
    "x-id": "TrackProductDialog_37_4",
    "x-dynamic": "false",
    "x-excluded": "true",
    children: /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)(_ui_dialog__WEBPACK_IMPORTED_MODULE_3__.DialogContent, {
      className: "max-w-md rounded-[28px] border-white/10 bg-[#111217]/95 p-7 text-white backdrop-blur-xl",
      "data-testid": "track-modal-container",
      children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)(_ui_dialog__WEBPACK_IMPORTED_MODULE_3__.DialogHeader, {
        className: "text-left",
        "x-file-name": "TrackProductDialog",
        "x-line-number": "39",
        "x-column": "8",
        "x-component": "DialogHeader",
        "x-id": "TrackProductDialog_39_8",
        "x-dynamic": "true",
        "x-excluded": "true",
        children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)(_Logo__WEBPACK_IMPORTED_MODULE_5__.LogoMark, {
          size: 40,
          "x-file-name": "TrackProductDialog",
          "x-line-number": "40",
          "x-column": "10",
          "x-component": "LogoMark",
          "x-id": "TrackProductDialog_40_10",
          "x-dynamic": "true"
        }, void 0, false, {
          fileName: _jsxFileName,
          lineNumber: 40,
          columnNumber: 11
        }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)(_ui_dialog__WEBPACK_IMPORTED_MODULE_3__.DialogTitle, {
          className: "mt-4 font-display text-2xl font-bold tracking-tight",
          "x-file-name": "TrackProductDialog",
          "x-line-number": "41",
          "x-column": "10",
          "x-component": "DialogTitle",
          "x-id": "TrackProductDialog_41_10",
          "x-dynamic": "false",
          children: ["Put the hound on the ", /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)("span", {
            className: "font-serif font-normal italic text-emerald-300",
            "x-file-name": "TrackProductDialog",
            "x-line-number": "41",
            "x-column": "108",
            "x-component": "span",
            "x-id": "TrackProductDialog_41_108",
            "x-dynamic": "false",
            children: "scent"
          }, void 0, false, {
            fileName: _jsxFileName,
            lineNumber: 41,
            columnNumber: 109
          }, undefined)]
        }, void 0, true, {
          fileName: _jsxFileName,
          lineNumber: 41,
          columnNumber: 11
        }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)(_ui_dialog__WEBPACK_IMPORTED_MODULE_3__.DialogDescription, {
          className: "text-slate-400",
          "x-file-name": "TrackProductDialog",
          "x-line-number": "42",
          "x-column": "10",
          "x-component": "DialogDescription",
          "x-id": "TrackProductDialog_42_10",
          "x-dynamic": "false",
          children: "Paste any product link. We'll watch every store and ping you when it drops."
        }, void 0, false, {
          fileName: _jsxFileName,
          lineNumber: 42,
          columnNumber: 11
        }, undefined)]
      }, void 0, true, {
        fileName: _jsxFileName,
        lineNumber: 39,
        columnNumber: 9
      }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)("form", {
        onSubmit: submit,
        className: "mt-2 flex flex-col gap-3.5",
        "x-file-name": "TrackProductDialog",
        "x-line-number": "44",
        "x-column": "8",
        "x-component": "form",
        "x-id": "TrackProductDialog_44_8",
        "x-dynamic": "true",
        "x-source-type": "computed",
        "x-source-editable": "false",
        children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)("div", {
          className: "relative",
          "x-file-name": "TrackProductDialog",
          "x-line-number": "45",
          "x-column": "10",
          "x-component": "div",
          "x-id": "TrackProductDialog_45_10",
          "x-dynamic": "false",
          children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)(lucide_react__WEBPACK_IMPORTED_MODULE_1__["default"], {
            className: "absolute left-4 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500",
            "x-file-name": "TrackProductDialog",
            "x-line-number": "46",
            "x-column": "12",
            "x-component": "Link2",
            "x-id": "TrackProductDialog_46_12",
            "x-dynamic": "false"
          }, void 0, false, {
            fileName: _jsxFileName,
            lineNumber: 46,
            columnNumber: 13
          }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)("input", {
            value: url,
            onChange: e => {
              setUrl(e.target.value);
              setError("");
            },
            placeholder: "https://www.amazon.com/dp/\u2026",
            className: `${field} pl-11`,
            "data-testid": "track-modal-url-input",
            "x-file-name": "TrackProductDialog",
            "x-line-number": "47",
            "x-column": "12",
            "x-component": "input",
            "x-id": "TrackProductDialog_47_12",
            "x-dynamic": "false"
          }, void 0, false, {
            fileName: _jsxFileName,
            lineNumber: 47,
            columnNumber: 13
          }, undefined)]
        }, void 0, true, {
          fileName: _jsxFileName,
          lineNumber: 45,
          columnNumber: 11
        }, undefined), error && /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)("p", {
          className: "-mt-1 text-xs text-amber-300",
          "data-testid": "track-modal-error",
          "x-file-name": "TrackProductDialog",
          "x-line-number": "49",
          "x-column": "20",
          "x-component": "p",
          "x-id": "TrackProductDialog_49_20",
          "x-dynamic": "true",
          "x-source-type": "state",
          "x-source-var": "error",
          "x-source-editable": "false",
          children: error
        }, void 0, false, {
          fileName: _jsxFileName,
          lineNumber: 49,
          columnNumber: 21
        }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)("input", {
          value: name,
          onChange: e => setName(e.target.value),
          placeholder: "Nickname (optional)",
          className: field,
          "data-testid": "track-modal-name-input",
          "x-file-name": "TrackProductDialog",
          "x-line-number": "50",
          "x-column": "10",
          "x-component": "input",
          "x-id": "TrackProductDialog_50_10",
          "x-dynamic": "false"
        }, void 0, false, {
          fileName: _jsxFileName,
          lineNumber: 50,
          columnNumber: 11
        }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)("div", {
          className: "relative",
          "x-file-name": "TrackProductDialog",
          "x-line-number": "51",
          "x-column": "10",
          "x-component": "div",
          "x-id": "TrackProductDialog_51_10",
          "x-dynamic": "false",
          children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)(lucide_react__WEBPACK_IMPORTED_MODULE_2__["default"], {
            className: "absolute left-4 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500",
            "x-file-name": "TrackProductDialog",
            "x-line-number": "52",
            "x-column": "12",
            "x-component": "Target",
            "x-id": "TrackProductDialog_52_12",
            "x-dynamic": "false"
          }, void 0, false, {
            fileName: _jsxFileName,
            lineNumber: 52,
            columnNumber: 13
          }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)("input", {
            type: "number",
            min: "0",
            value: target,
            onChange: e => setTarget(e.target.value),
            placeholder: `Target price in ${currency} (optional)`,
            className: `${field} pl-11`,
            "data-testid": "track-modal-target-input",
            "x-file-name": "TrackProductDialog",
            "x-line-number": "53",
            "x-column": "12",
            "x-component": "input",
            "x-id": "TrackProductDialog_53_12",
            "x-dynamic": "false"
          }, void 0, false, {
            fileName: _jsxFileName,
            lineNumber: 53,
            columnNumber: 13
          }, undefined)]
        }, void 0, true, {
          fileName: _jsxFileName,
          lineNumber: 51,
          columnNumber: 11
        }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)("label", {
          className: "flex items-center justify-between rounded-2xl border border-white/10 bg-white/[0.03] px-4 py-3 text-sm",
          "x-file-name": "TrackProductDialog",
          "x-line-number": "55",
          "x-column": "10",
          "x-component": "label",
          "x-id": "TrackProductDialog_55_10",
          "x-dynamic": "false",
          children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)("span", {
            className: "text-slate-300",
            "x-file-name": "TrackProductDialog",
            "x-line-number": "56",
            "x-column": "12",
            "x-component": "span",
            "x-id": "TrackProductDialog_56_12",
            "x-dynamic": "false",
            children: "Notify me on every drop"
          }, void 0, false, {
            fileName: _jsxFileName,
            lineNumber: 56,
            columnNumber: 13
          }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)(_ui_switch__WEBPACK_IMPORTED_MODULE_4__.Switch, {
            checked: notify,
            onCheckedChange: setNotify,
            className: "data-[state=checked]:bg-emerald-400",
            "data-testid": "track-modal-notify-switch"
          }, void 0, false, {
            fileName: _jsxFileName,
            lineNumber: 57,
            columnNumber: 13
          }, undefined)]
        }, void 0, true, {
          fileName: _jsxFileName,
          lineNumber: 55,
          columnNumber: 11
        }, undefined), /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_7__.jsxDEV)("button", {
          type: "submit",
          className: "mt-2 rounded-full bg-emerald-400 py-3.5 text-sm font-semibold text-[#04140D] transition-colors hover:bg-emerald-300 active:scale-[0.98]",
          "data-testid": "track-modal-submit-btn",
          "x-file-name": "TrackProductDialog",
          "x-line-number": "59",
          "x-column": "10",
          "x-component": "button",
          "x-id": "TrackProductDialog_59_10",
          "x-dynamic": "false",
          children: "Start tracking"
        }, void 0, false, {
          fileName: _jsxFileName,
          lineNumber: 59,
          columnNumber: 11
        }, undefined)]
      }, void 0, true, {
        fileName: _jsxFileName,
        lineNumber: 44,
        columnNumber: 9
      }, undefined)]
    }, void 0, true, {
      fileName: _jsxFileName,
      lineNumber: 38,
      columnNumber: 7
    }, undefined)
  }, void 0, false, {
    fileName: _jsxFileName,
    lineNumber: 37,
    columnNumber: 5
  }, undefined);
};
_s(TrackProductDialog, "TWHS2ypmKuKAPXmnH2VuUmx6v+c=", false, function () {
  return [_PriceHoundContext__WEBPACK_IMPORTED_MODULE_6__.usePH];
});
_c = TrackProductDialog;
var _c;
__webpack_require__.$Refresh$.register(_c, "TrackProductDialog");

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
