components/pricehound/PriceHoundContext.jsx"
/*!*********************************************************!*\
  !*** ./src/components/pricehound/PriceHoundContext.jsx ***!
  \*********************************************************/
(module, __webpack_exports__, __webpack_require__) {

"use strict";
__webpack_require__.r(__webpack_exports__);
/* harmony export */ __webpack_require__.d(__webpack_exports__, {
/* harmony export */   PriceHoundProvider: () => (/* binding */ PriceHoundProvider),
/* harmony export */   usePH: () => (/* binding */ usePH)
/* harmony export */ });
/* harmony import */ var react__WEBPACK_IMPORTED_MODULE_0__ = __webpack_require__(/*! react */ "./node_modules/react/index.js");
/* harmony import */ var react__WEBPACK_IMPORTED_MODULE_0___default = /*#__PURE__*/__webpack_require__.n(react__WEBPACK_IMPORTED_MODULE_0__);
/* harmony import */ var sonner__WEBPACK_IMPORTED_MODULE_1__ = __webpack_require__(/*! sonner */ "./node_modules/sonner/dist/index.mjs");
/* harmony import */ var _data__WEBPACK_IMPORTED_MODULE_2__ = __webpack_require__(/*! ./data */ "./src/components/pricehound/data.js");
/* harmony import */ var react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_3__ = __webpack_require__(/*! react/jsx-dev-runtime */ "./node_modules/react/jsx-dev-runtime.js");
/* provided dependency */ var __react_refresh_utils__ = __webpack_require__(/*! ./node_modules/@pmmmwh/react-refresh-webpack-plugin/lib/runtime/RefreshUtils.js */ "./node_modules/@pmmmwh/react-refresh-webpack-plugin/lib/runtime/RefreshUtils.js");
__webpack_require__.$Refresh$.runtime = __webpack_require__(/*! ./node_modules/react-refresh/runtime.js */ "./node_modules/react-refresh/runtime.js");

var _jsxFileName = "/app/frontend/src/components/pricehound/PriceHoundContext.jsx",
  _s = __webpack_require__.$Refresh$.signature(),
  _s2 = __webpack_require__.$Refresh$.signature();




const Ctx = /*#__PURE__*/(0,react__WEBPACK_IMPORTED_MODULE_0__.createContext)(null);
const RATES_URL = "https://open.er-api.com/v6/latest/USD";
const load = (key, fallback) => {
  try {
    const v = localStorage.getItem(key);
    return v ? JSON.parse(v) : fallback;
  } catch {
    return fallback;
  }
};
const PriceHoundProvider = ({
  children
}) => {
  _s();
  const [currency, setCurrency] = (0,react__WEBPACK_IMPORTED_MODULE_0__.useState)(() => load("ph.currency", "USD"));
  const [rates, setRates] = (0,react__WEBPACK_IMPORTED_MODULE_0__.useState)(_data__WEBPACK_IMPORTED_MODULE_2__.FALLBACK_RATES);
  const [ratesMeta, setRatesMeta] = (0,react__WEBPACK_IMPORTED_MODULE_0__.useState)({
    live: false,
    updated: null
  });
  const [tracked, setTracked] = (0,react__WEBPACK_IMPORTED_MODULE_0__.useState)(() => load("ph.tracked", []));
  const [settings, setSettings] = (0,react__WEBPACK_IMPORTED_MODULE_0__.useState)(() => load("ph.settings", {
    streamSpeed: 5,
    alerts: true,
    compact: false
  }));
  (0,react__WEBPACK_IMPORTED_MODULE_0__.useEffect)(() => {
    fetch(RATES_URL).then(r => r.json()).then(d => {
      if ((d === null || d === void 0 ? void 0 : d.result) !== "success") return;
      const r = d.rates;
      setRates({
        USD: 1,
        EUR: r.EUR,
        GBP: r.GBP,
        INR: r.INR,
        JPY: r.JPY
      });
      setRatesMeta({
        live: true,
        updated: d.time_last_update_utc
      });
    }).catch(() => setRatesMeta({
      live: false,
      updated: null
    }));
  }, []);
  (0,react__WEBPACK_IMPORTED_MODULE_0__.useEffect)(() => localStorage.setItem("ph.currency", JSON.stringify(currency)), [currency]);
  (0,react__WEBPACK_IMPORTED_MODULE_0__.useEffect)(() => localStorage.setItem("ph.tracked", JSON.stringify(tracked)), [tracked]);
  (0,react__WEBPACK_IMPORTED_MODULE_0__.useEffect)(() => localStorage.setItem("ph.settings", JSON.stringify(settings)), [settings]);
  const format = (0,react__WEBPACK_IMPORTED_MODULE_0__.useCallback)(usd => {
    const v = usd * (rates[currency] || 1);
    const whole = currency === "JPY" || currency === "INR" || v >= 1000 || Number.isInteger(v);
    return new Intl.NumberFormat("en-US", {
      style: "currency",
      currency,
      maximumFractionDigits: whole ? 0 : 2,
      minimumFractionDigits: whole ? 0 : 2
    }).format(whole ? Math.round(v) : v);
  }, [currency, rates]);
  const isTracked = (0,react__WEBPACK_IMPORTED_MODULE_0__.useCallback)(id => tracked.some(t => t.id === id), [tracked]);
  const track = (0,react__WEBPACK_IMPORTED_MODULE_0__.useCallback)(item => {
    if (tracked.some(t => t.id === item.id && t.target === item.target)) {
      (0,sonner__WEBPACK_IMPORTED_MODULE_1__.toast)("Already on the hound's radar", {
        description: item.name
      });
      return;
    }
    setTracked(prev => [{
      ...item,
      addedAt: new Date().toISOString()
    }, ...prev.filter(t => t.id !== item.id)]);
    sonner__WEBPACK_IMPORTED_MODULE_1__.toast.success(item.target ? "Price alert set" : "Now tracking", {
      description: item.target ? `${item.name} · alert at ${format(item.target)}` : item.name
    });
  }, [tracked, format]);
  const untrack = (0,react__WEBPACK_IMPORTED_MODULE_0__.useCallback)(id => {
    setTracked(prev => prev.filter(t => t.id !== id));
    (0,sonner__WEBPACK_IMPORTED_MODULE_1__.toast)("Removed from tracking");
  }, []);
  const value = (0,react__WEBPACK_IMPORTED_MODULE_0__.useMemo)(() => ({
    currency,
    setCurrency,
    rates,
    ratesMeta,
    format,
    tracked,
    track,
    untrack,
    isTracked,
    setTracked,
    settings,
    setSettings
  }), [currency, rates, ratesMeta, format, tracked, track, untrack, isTracked, settings]);
  return /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_3__.jsxDEV)(Ctx.Provider, {
    value: value,
    children: children
  }, void 0, false, {
    fileName: _jsxFileName,
    lineNumber: 79,
    columnNumber: 10
  }, undefined);
};
_s(PriceHoundProvider, "dkedBB080utFvRFL7YjLJXWgY8c=");
_c = PriceHoundProvider;
const usePH = () => {
  _s2();
  return (0,react__WEBPACK_IMPORTED_MODULE_0__.useContext)(Ctx);
};
_s2(usePH, "gDsCjeeItUuvgOWf1v4qoK9RF6k=");
var _c;
__webpack_require__.$Refresh$.register(_c, "PriceHoundProvider");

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
