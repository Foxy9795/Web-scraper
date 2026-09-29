components/pricehound/data.js"
/*!*******************************************!*\
  !*** ./src/components/pricehound/data.js ***!
  \*******************************************/
(module, __webpack_exports__, __webpack_require__) {

"use strict";
__webpack_require__.r(__webpack_exports__);
/* harmony export */ __webpack_require__.d(__webpack_exports__, {
/* harmony export */   CURRENCIES: () => (/* binding */ CURRENCIES),
/* harmony export */   FALLBACK_RATES: () => (/* binding */ FALLBACK_RATES),
/* harmony export */   FILTERS: () => (/* binding */ FILTERS),
/* harmony export */   HERO: () => (/* binding */ HERO),
/* harmony export */   IMAGES: () => (/* binding */ IMAGES),
/* harmony export */   MARQUEE_ITEMS: () => (/* binding */ MARQUEE_ITEMS),
/* harmony export */   PRODUCTS: () => (/* binding */ PRODUCTS),
/* harmony export */   STORES: () => (/* binding */ STORES),
/* harmony export */   STREAM_POOL: () => (/* binding */ STREAM_POOL),
/* harmony export */   applyFilter: () => (/* binding */ applyFilter),
/* harmony export */   dropPct: () => (/* binding */ dropPct),
/* harmony export */   makeHistory: () => (/* binding */ makeHistory)
/* harmony export */ });
/* provided dependency */ var __react_refresh_utils__ = __webpack_require__(/*! ./node_modules/@pmmmwh/react-refresh-webpack-plugin/lib/runtime/RefreshUtils.js */ "./node_modules/@pmmmwh/react-refresh-webpack-plugin/lib/runtime/RefreshUtils.js");
__webpack_require__.$Refresh$.runtime = __webpack_require__(/*! ./node_modules/react-refresh/runtime.js */ "./node_modules/react-refresh/runtime.js");

const IMG = "/products/";
const IMAGES = {
  headphones: `${IMG}headphones.jpg`,
  laptop: `${IMG}laptop.jpg`,
  laptopSilver: `${IMG}laptopSilver.jpg`,
  gpu: `${IMG}gpu.jpg`,
  gpuWhite: `${IMG}gpuWhite.jpg`,
  sneaker: `${IMG}sneaker.jpg`,
  runner: `${IMG}runner.jpg`,
  watch: `${IMG}watch.jpg`,
  earbuds: `${IMG}earbuds.jpg`,
  camera: `${IMG}camera.jpg`,
  console: `${IMG}console.jpg`,
  espresso: `${IMG}espresso.jpg`
};
const STORES = {
  amazon: {
    name: "Amazon",
    short: "a",
    bg: "#FF9900",
    fg: "#111111"
  },
  bestbuy: {
    name: "Best Buy",
    short: "BB",
    bg: "#FFE000",
    fg: "#0046BE"
  },
  walmart: {
    name: "Walmart",
    short: "W",
    bg: "#0071CE",
    fg: "#FFC220"
  },
  bh: {
    name: "B&H",
    short: "B&H",
    bg: "#111111",
    fg: "#E4002B"
  },
  target: {
    name: "Target",
    short: "◎",
    bg: "#CC0000",
    fg: "#FFFFFF"
  },
  newegg: {
    name: "Newegg",
    short: "N",
    bg: "#F7931E",
    fg: "#1B2A4A"
  },
  stockx: {
    name: "StockX",
    short: "X",
    bg: "#08A05C",
    fg: "#FFFFFF"
  },
  apple: {
    name: "Apple",
    short: "",
    bg: "#F5F5F7",
    fg: "#111111"
  }
};
const CURRENCIES = [{
  code: "USD",
  label: "US Dollar",
  symbol: "$"
}, {
  code: "EUR",
  label: "Euro",
  symbol: "€"
}, {
  code: "GBP",
  label: "British Pound",
  symbol: "£"
}, {
  code: "INR",
  label: "Indian Rupee",
  symbol: "₹"
}, {
  code: "JPY",
  label: "Japanese Yen",
  symbol: "¥"
}];
const FALLBACK_RATES = {
  USD: 1,
  EUR: 0.92,
  GBP: 0.79,
  INR: 83.2,
  JPY: 154.5
};
const seeded = seed => {
  let s = seed;
  return () => {
    s = (s * 9301 + 49297) % 233280;
    return s / 233280;
  };
};
const makeHistory = (seed, msrp, current, days = 90) => {
  const rnd = seeded(seed);
  const pts = [];
  let p = msrp * (0.94 + rnd() * 0.05);
  for (let i = 0; i < days; i++) {
    const t = i / (days - 1);
    const target = msrp - (msrp - current) * Math.pow(t, 1.6);
    p = p + (target - p) * 0.25 + (rnd() - 0.5) * msrp * 0.035;
    if (i % 23 === 11) p += msrp * 0.05;
    pts.push(Math.max(current, Math.round(p)));
  }
  pts[days - 1] = current;
  return pts;
};
const HERO = {
  id: "sony-xm5",
  brand: "Sony",
  name: "WH-1000XM5",
  full: "Sony WH-1000XM5 Wireless Noise-Cancelling Headphones",
  category: "Headphones",
  image: IMAGES.headphones,
  msrp: 429,
  price: 248,
  low90: 248,
  avg90: 342,
  stores: [{
    id: "amazon",
    price: 248,
    ship: "Free 1-day",
    stock: "In stock"
  }, {
    id: "bestbuy",
    price: 279,
    ship: "Pickup today",
    stock: "12 nearby"
  }, {
    id: "bh",
    price: 299,
    ship: "Free 2-day",
    stock: "In stock"
  }, {
    id: "target",
    price: 329,
    ship: "Free 3-day",
    stock: "Low stock"
  }]
};
HERO.history = makeHistory(7, HERO.msrp, HERO.price);
const P = o => ({
  ...o,
  history: makeHistory(o.seed, o.msrp, o.price, 60)
});
_c = P;
const PRODUCTS = [P({
  id: "mbp-14",
  seed: 11,
  brand: "Apple",
  name: 'MacBook Pro 14" M4 Pro',
  category: "MacBooks",
  image: IMAGES.laptop,
  msrp: 1999,
  price: 1649,
  low90: 1649,
  stock: 9,
  endsIn: 5 * 3600 + 1200,
  stores: [{
    id: "amazon",
    price: 1649
  }, {
    id: "bestbuy",
    price: 1699
  }, {
    id: "bh",
    price: 1749
  }, {
    id: "apple",
    price: 1999
  }]
}), P({
  id: "rtx-4080s",
  seed: 23,
  brand: "NVIDIA",
  name: "GeForce RTX 4080 Super OC",
  category: "GPUs",
  image: IMAGES.gpu,
  msrp: 1199,
  price: 949,
  low90: 929,
  stock: 4,
  endsIn: 2 * 3600 + 540,
  stores: [{
    id: "newegg",
    price: 949
  }, {
    id: "amazon",
    price: 999
  }, {
    id: "bestbuy",
    price: 1049
  }, {
    id: "walmart",
    price: 1091
  }]
}), P({
  id: "court-85",
  seed: 31,
  brand: "Heritage",
  name: "Court Classic '85 Emerald",
  category: "Sneakers",
  image: IMAGES.sneaker,
  msrp: 180,
  price: 84,
  low90: 84,
  stock: 17,
  endsIn: 3 * 3600 + 2400,
  stores: [{
    id: "stockx",
    price: 84
  }, {
    id: "amazon",
    price: 112
  }, {
    id: "walmart",
    price: 129
  }, {
    id: "target",
    price: 149
  }]
}), P({
  id: "airpods-pro-2",
  seed: 41,
  brand: "Apple",
  name: "AirPods Pro 2 USB-C",
  category: "Headphones",
  image: IMAGES.earbuds,
  msrp: 249,
  price: 154,
  low90: 149,
  stock: 31,
  endsIn: 1 * 3600 + 1800,
  stores: [{
    id: "amazon",
    price: 154
  }, {
    id: "walmart",
    price: 169
  }, {
    id: "target",
    price: 189
  }, {
    id: "apple",
    price: 249
  }]
}), P({
  id: "mba-13",
  seed: 53,
  brand: "Apple",
  name: 'MacBook Air 13" M3',
  category: "MacBooks",
  image: IMAGES.laptopSilver,
  msrp: 1099,
  price: 799,
  low90: 799,
  stock: 22,
  endsIn: 7 * 3600,
  stores: [{
    id: "bestbuy",
    price: 799
  }, {
    id: "amazon",
    price: 849
  }, {
    id: "bh",
    price: 899
  }, {
    id: "apple",
    price: 1099
  }]
}), P({
  id: "dualsense",
  seed: 61,
  brand: "Sony",
  name: "DualSense Wireless Controller",
  category: "Gaming",
  image: IMAGES.console,
  msrp: 74,
  price: 49,
  low90: 49,
  stock: 6,
  endsIn: 45 * 60,
  stores: [{
    id: "walmart",
    price: 49
  }, {
    id: "amazon",
    price: 54
  }, {
    id: "target",
    price: 64
  }, {
    id: "bestbuy",
    price: 74
  }]
}), P({
  id: "rtx-4070-white",
  seed: 71,
  brand: "ASUS",
  name: "RTX 4070 Super Frost Edition",
  category: "GPUs",
  image: IMAGES.gpuWhite,
  msrp: 649,
  price: 529,
  low90: 519,
  stock: 11,
  endsIn: 4 * 3600 + 300,
  stores: [{
    id: "bh",
    price: 529
  }, {
    id: "newegg",
    price: 559
  }, {
    id: "amazon",
    price: 589
  }, {
    id: "bestbuy",
    price: 649
  }]
}), P({
  id: "watch-ultra-2",
  seed: 83,
  brand: "Apple",
  name: "Watch Ultra 2 Titanium",
  category: "Wearables",
  image: IMAGES.watch,
  msrp: 799,
  price: 649,
  low90: 629,
  stock: 14,
  endsIn: 6 * 3600 + 900,
  stores: [{
    id: "amazon",
    price: 649
  }, {
    id: "target",
    price: 679
  }, {
    id: "bestbuy",
    price: 699
  }, {
    id: "apple",
    price: 799
  }]
}), P({
  id: "volt-runner",
  seed: 97,
  brand: "Stride Lab",
  name: "Volt Runner Carbon",
  category: "Sneakers",
  image: IMAGES.runner,
  msrp: 220,
  price: 96,
  low90: 96,
  stock: 8,
  endsIn: 2 * 3600 + 3000,
  stores: [{
    id: "stockx",
    price: 96
  }, {
    id: "amazon",
    price: 129
  }, {
    id: "walmart",
    price: 149
  }, {
    id: "target",
    price: 172
  }]
}), P({
  id: "a7c-ii",
  seed: 101,
  brand: "Sony",
  name: "Alpha 7C II Mirrorless",
  category: "Cameras",
  image: IMAGES.camera,
  msrp: 2199,
  price: 1798,
  low90: 1798,
  stock: 5,
  endsIn: 8 * 3600,
  stores: [{
    id: "bh",
    price: 1798
  }, {
    id: "amazon",
    price: 1848
  }, {
    id: "bestbuy",
    price: 1998
  }, {
    id: "walmart",
    price: 2140
  }]
}), P({
  id: "xm5-cat",
  seed: 7,
  brand: "Sony",
  name: "WH-1000XM5 Midnight",
  category: "Headphones",
  image: IMAGES.headphones,
  msrp: 429,
  price: 248,
  low90: 248,
  stock: 19,
  endsIn: 3 * 3600 + 120,
  stores: [{
    id: "amazon",
    price: 248
  }, {
    id: "bestbuy",
    price: 279
  }, {
    id: "bh",
    price: 299
  }, {
    id: "target",
    price: 329
  }]
}), P({
  id: "espresso",
  seed: 113,
  brand: "Rocket",
  name: "Appartamento Serie Nera",
  category: "Home",
  image: IMAGES.espresso,
  msrp: 1850,
  price: 1390,
  low90: 1390,
  stock: 3,
  endsIn: 1 * 3600 + 400,
  stores: [{
    id: "amazon",
    price: 1390
  }, {
    id: "walmart",
    price: 1499
  }, {
    id: "target",
    price: 1649
  }, {
    id: "bestbuy",
    price: 1850
  }]
})];
const FILTERS = [{
  id: "all",
  label: "Everything"
}, {
  id: "gpus",
  label: "GPUs"
}, {
  id: "macbooks",
  label: "MacBooks"
}, {
  id: "sneakers",
  label: "Sneakers"
}, {
  id: "headphones",
  label: "Headphones"
}, {
  id: "under-100",
  label: "Under $100"
}, {
  id: "50-drops",
  label: "50%+ Drops"
}];
const dropPct = p => Math.round((1 - p.price / p.msrp) * 100);
const applyFilter = (list, filter, query) => {
  const q = query.trim().toLowerCase();
  return list.filter(p => {
    const hay = `${p.brand} ${p.name} ${p.category}`.toLowerCase();
    if (q && !hay.includes(q)) return false;
    if (filter === "gpus") return p.category === "GPUs";
    if (filter === "macbooks") return p.category === "MacBooks";
    if (filter === "sneakers") return p.category === "Sneakers";
    if (filter === "headphones") return p.category === "Headphones";
    if (filter === "under-100") return p.price < 100;
    if (filter === "50-drops") return dropPct(p) >= 50;
    return true;
  });
};
const STREAM_POOL = [{
  name: "Galaxy S25 Ultra 512GB",
  store: "amazon",
  from: 1419,
  to: 1099,
  image: IMAGES.camera
}, {
  name: "RTX 4080 Super OC",
  store: "newegg",
  from: 1049,
  to: 949,
  image: IMAGES.gpu
}, {
  name: "AirPods Pro 2",
  store: "walmart",
  from: 199,
  to: 154,
  image: IMAGES.earbuds
}, {
  name: "Court Classic '85",
  store: "stockx",
  from: 138,
  to: 84,
  image: IMAGES.sneaker
}, {
  name: 'MacBook Air 13" M3',
  store: "bestbuy",
  from: 999,
  to: 799,
  image: IMAGES.laptopSilver
}, {
  name: "DualSense Controller",
  store: "target",
  from: 69,
  to: 49,
  image: IMAGES.console
}, {
  name: "Watch Ultra 2",
  store: "amazon",
  from: 739,
  to: 649,
  image: IMAGES.watch
}, {
  name: "Alpha 7C II Body",
  store: "bh",
  from: 1998,
  to: 1798,
  image: IMAGES.camera
}, {
  name: "Volt Runner Carbon",
  store: "stockx",
  from: 160,
  to: 96,
  image: IMAGES.runner
}, {
  name: "RTX 4070 Super Frost",
  store: "bh",
  from: 599,
  to: 529,
  image: IMAGES.gpuWhite
}, {
  name: "WH-1000XM5",
  store: "amazon",
  from: 299,
  to: 248,
  image: IMAGES.headphones
}, {
  name: "Appartamento Nera",
  store: "walmart",
  from: 1620,
  to: 1390,
  image: IMAGES.espresso
}, {
  name: 'MacBook Pro 14" M4',
  store: "amazon",
  from: 1799,
  to: 1649,
  image: IMAGES.laptop
}];
const MARQUEE_ITEMS = ["Amazon", "−42% Sony XM5", "Best Buy", "−53% Court '85", "Walmart", "−21% RTX 4080S", "B&H Photo", "−56% Volt Runner", "Newegg", "−27% MacBook Air", "StockX", "−38% AirPods Pro", "Target"];
var _c;
__webpack_require__.$Refresh$.register(_c, "P");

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
