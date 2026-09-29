components/ui/dropdown-menu.jsx"
/*!*********************************************!*\
  !*** ./src/components/ui/dropdown-menu.jsx ***!
  \*********************************************/
(module, __webpack_exports__, __webpack_require__) {

"use strict";
__webpack_require__.r(__webpack_exports__);
/* harmony export */ __webpack_require__.d(__webpack_exports__, {
/* harmony export */   DropdownMenu: () => (/* binding */ DropdownMenu),
/* harmony export */   DropdownMenuCheckboxItem: () => (/* binding */ DropdownMenuCheckboxItem),
/* harmony export */   DropdownMenuContent: () => (/* binding */ DropdownMenuContent),
/* harmony export */   DropdownMenuGroup: () => (/* binding */ DropdownMenuGroup),
/* harmony export */   DropdownMenuItem: () => (/* binding */ DropdownMenuItem),
/* harmony export */   DropdownMenuLabel: () => (/* binding */ DropdownMenuLabel),
/* harmony export */   DropdownMenuPortal: () => (/* binding */ DropdownMenuPortal),
/* harmony export */   DropdownMenuRadioGroup: () => (/* binding */ DropdownMenuRadioGroup),
/* harmony export */   DropdownMenuRadioItem: () => (/* binding */ DropdownMenuRadioItem),
/* harmony export */   DropdownMenuSeparator: () => (/* binding */ DropdownMenuSeparator),
/* harmony export */   DropdownMenuShortcut: () => (/* binding */ DropdownMenuShortcut),
/* harmony export */   DropdownMenuSub: () => (/* binding */ DropdownMenuSub),
/* harmony export */   DropdownMenuSubContent: () => (/* binding */ DropdownMenuSubContent),
/* harmony export */   DropdownMenuSubTrigger: () => (/* binding */ DropdownMenuSubTrigger),
/* harmony export */   DropdownMenuTrigger: () => (/* binding */ DropdownMenuTrigger)
/* harmony export */ });
/* harmony import */ var react__WEBPACK_IMPORTED_MODULE_0__ = __webpack_require__(/*! react */ "./node_modules/react/index.js");
/* harmony import */ var react__WEBPACK_IMPORTED_MODULE_0___default = /*#__PURE__*/__webpack_require__.n(react__WEBPACK_IMPORTED_MODULE_0__);
/* harmony import */ var _radix_ui_react_dropdown_menu__WEBPACK_IMPORTED_MODULE_1__ = __webpack_require__(/*! @radix-ui/react-dropdown-menu */ "./node_modules/@radix-ui/react-dropdown-menu/dist/index.mjs");
/* harmony import */ var lucide_react__WEBPACK_IMPORTED_MODULE_2__ = __webpack_require__(/*! lucide-react */ "./node_modules/lucide-react/dist/esm/icons/check.js");
/* harmony import */ var lucide_react__WEBPACK_IMPORTED_MODULE_3__ = __webpack_require__(/*! lucide-react */ "./node_modules/lucide-react/dist/esm/icons/chevron-right.js");
/* harmony import */ var lucide_react__WEBPACK_IMPORTED_MODULE_4__ = __webpack_require__(/*! lucide-react */ "./node_modules/lucide-react/dist/esm/icons/circle.js");
/* harmony import */ var _lib_utils__WEBPACK_IMPORTED_MODULE_5__ = __webpack_require__(/*! @/lib/utils */ "./src/lib/utils.js");
/* harmony import */ var react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_6__ = __webpack_require__(/*! react/jsx-dev-runtime */ "./node_modules/react/jsx-dev-runtime.js");
/* provided dependency */ var __react_refresh_utils__ = __webpack_require__(/*! ./node_modules/@pmmmwh/react-refresh-webpack-plugin/lib/runtime/RefreshUtils.js */ "./node_modules/@pmmmwh/react-refresh-webpack-plugin/lib/runtime/RefreshUtils.js");
__webpack_require__.$Refresh$.runtime = __webpack_require__(/*! ./node_modules/react-refresh/runtime.js */ "./node_modules/react-refresh/runtime.js");

var _jsxFileName = "/app/frontend/src/components/ui/dropdown-menu.jsx";





const DropdownMenu = _radix_ui_react_dropdown_menu__WEBPACK_IMPORTED_MODULE_1__.Root;
const DropdownMenuTrigger = _radix_ui_react_dropdown_menu__WEBPACK_IMPORTED_MODULE_1__.Trigger;
const DropdownMenuGroup = _radix_ui_react_dropdown_menu__WEBPACK_IMPORTED_MODULE_1__.Group;
const DropdownMenuPortal = _radix_ui_react_dropdown_menu__WEBPACK_IMPORTED_MODULE_1__.Portal;
const DropdownMenuSub = _radix_ui_react_dropdown_menu__WEBPACK_IMPORTED_MODULE_1__.Sub;
const DropdownMenuRadioGroup = _radix_ui_react_dropdown_menu__WEBPACK_IMPORTED_MODULE_1__.RadioGroup;
const DropdownMenuSubTrigger = /*#__PURE__*/react__WEBPACK_IMPORTED_MODULE_0__.forwardRef(_c = ({
  className,
  inset,
  children,
  ...props
}, ref) => /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_6__.jsxDEV)(_radix_ui_react_dropdown_menu__WEBPACK_IMPORTED_MODULE_1__.SubTrigger, {
  ref: ref,
  className: (0,_lib_utils__WEBPACK_IMPORTED_MODULE_5__.cn)("flex cursor-default select-none items-center gap-2 rounded-sm px-2 py-1.5 text-sm outline-none focus:bg-accent data-[state=open]:bg-accent [&_svg]:pointer-events-none [&_svg]:size-4 [&_svg]:shrink-0", inset && "pl-8", className),
  "x-file-name": "dropdown-menu",
  "x-line-number": "20",
  "x-column": "2",
  "x-component": "SubTrigger",
  "x-id": "dropdown-menu_20_2",
  "x-dynamic": "true",
  "x-excluded": "true",
  "x-source-type": "prop",
  "x-source-var": "children",
  "x-source-editable": "false",
  ...props,
  children: [children, /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_6__.jsxDEV)(lucide_react__WEBPACK_IMPORTED_MODULE_3__["default"], {
    className: "ml-auto"
  }, void 0, false, {
    fileName: _jsxFileName,
    lineNumber: 29,
    columnNumber: 5
  }, undefined)]
}, void 0, true, {
  fileName: _jsxFileName,
  lineNumber: 20,
  columnNumber: 3
}, undefined));
_c2 = DropdownMenuSubTrigger;
DropdownMenuSubTrigger.displayName = _radix_ui_react_dropdown_menu__WEBPACK_IMPORTED_MODULE_1__.SubTrigger.displayName;
const DropdownMenuSubContent = /*#__PURE__*/react__WEBPACK_IMPORTED_MODULE_0__.forwardRef(_c3 = ({
  className,
  ...props
}, ref) => /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_6__.jsxDEV)(_radix_ui_react_dropdown_menu__WEBPACK_IMPORTED_MODULE_1__.SubContent, {
  ref: ref,
  className: (0,_lib_utils__WEBPACK_IMPORTED_MODULE_5__.cn)("z-50 min-w-[8rem] overflow-hidden rounded-md border bg-popover p-1 text-popover-foreground shadow-lg data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0 data-[state=closed]:zoom-out-95 data-[state=open]:zoom-in-95 data-[side=bottom]:slide-in-from-top-2 data-[side=left]:slide-in-from-right-2 data-[side=right]:slide-in-from-left-2 data-[side=top]:slide-in-from-bottom-2 origin-[--radix-dropdown-menu-content-transform-origin]", className),
  "x-file-name": "dropdown-menu",
  "x-line-number": "36",
  "x-column": "2",
  "x-component": "SubContent",
  "x-id": "dropdown-menu_36_2",
  "x-dynamic": "true",
  "x-excluded": "true",
  ...props
}, void 0, false, {
  fileName: _jsxFileName,
  lineNumber: 36,
  columnNumber: 3
}, undefined));
_c4 = DropdownMenuSubContent;
DropdownMenuSubContent.displayName = _radix_ui_react_dropdown_menu__WEBPACK_IMPORTED_MODULE_1__.SubContent.displayName;
const DropdownMenuContent = /*#__PURE__*/react__WEBPACK_IMPORTED_MODULE_0__.forwardRef(_c5 = ({
  className,
  sideOffset = 4,
  ...props
}, ref) => /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_6__.jsxDEV)(_radix_ui_react_dropdown_menu__WEBPACK_IMPORTED_MODULE_1__.Portal, {
  "x-file-name": "dropdown-menu",
  "x-line-number": "48",
  "x-column": "2",
  "x-component": "Portal",
  "x-id": "dropdown-menu_48_2",
  "x-dynamic": "false",
  "x-excluded": "true",
  children: /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_6__.jsxDEV)(_radix_ui_react_dropdown_menu__WEBPACK_IMPORTED_MODULE_1__.Content, {
    ref: ref,
    sideOffset: sideOffset,
    className: (0,_lib_utils__WEBPACK_IMPORTED_MODULE_5__.cn)("z-50 max-h-[var(--radix-dropdown-menu-content-available-height)] min-w-[8rem] overflow-y-auto overflow-x-hidden rounded-md border bg-popover p-1 text-popover-foreground shadow-md", "data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0 data-[state=closed]:zoom-out-95 data-[state=open]:zoom-in-95 data-[side=bottom]:slide-in-from-top-2 data-[side=left]:slide-in-from-right-2 data-[side=right]:slide-in-from-left-2 data-[side=top]:slide-in-from-bottom-2 origin-[--radix-dropdown-menu-content-transform-origin]", className),
    "x-file-name": "dropdown-menu",
    "x-line-number": "49",
    "x-column": "4",
    "x-component": "Content",
    "x-id": "dropdown-menu_49_4",
    "x-dynamic": "true",
    "x-excluded": "true",
    ...props
  }, void 0, false, {
    fileName: _jsxFileName,
    lineNumber: 49,
    columnNumber: 5
  }, undefined)
}, void 0, false, {
  fileName: _jsxFileName,
  lineNumber: 48,
  columnNumber: 3
}, undefined));
_c6 = DropdownMenuContent;
DropdownMenuContent.displayName = _radix_ui_react_dropdown_menu__WEBPACK_IMPORTED_MODULE_1__.Content.displayName;
const DropdownMenuItem = /*#__PURE__*/react__WEBPACK_IMPORTED_MODULE_0__.forwardRef(_c7 = ({
  className,
  inset,
  ...props
}, ref) => /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_6__.jsxDEV)(_radix_ui_react_dropdown_menu__WEBPACK_IMPORTED_MODULE_1__.Item, {
  ref: ref,
  className: (0,_lib_utils__WEBPACK_IMPORTED_MODULE_5__.cn)("relative flex cursor-default select-none items-center gap-2 rounded-sm px-2 py-1.5 text-sm outline-none transition-colors focus:bg-accent focus:text-accent-foreground data-[disabled]:pointer-events-none data-[disabled]:opacity-50 [&>svg]:size-4 [&>svg]:shrink-0", inset && "pl-8", className),
  "x-file-name": "dropdown-menu",
  "x-line-number": "63",
  "x-column": "2",
  "x-component": "Item",
  "x-id": "dropdown-menu_63_2",
  "x-dynamic": "true",
  ...props
}, void 0, false, {
  fileName: _jsxFileName,
  lineNumber: 63,
  columnNumber: 3
}, undefined));
_c8 = DropdownMenuItem;
DropdownMenuItem.displayName = _radix_ui_react_dropdown_menu__WEBPACK_IMPORTED_MODULE_1__.Item.displayName;
const DropdownMenuCheckboxItem = /*#__PURE__*/react__WEBPACK_IMPORTED_MODULE_0__.forwardRef(_c9 = ({
  className,
  children,
  checked,
  ...props
}, ref) => /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_6__.jsxDEV)(_radix_ui_react_dropdown_menu__WEBPACK_IMPORTED_MODULE_1__.CheckboxItem, {
  ref: ref,
  className: (0,_lib_utils__WEBPACK_IMPORTED_MODULE_5__.cn)("relative flex cursor-default select-none items-center rounded-sm py-1.5 pl-8 pr-2 text-sm outline-none transition-colors focus:bg-accent focus:text-accent-foreground data-[disabled]:pointer-events-none data-[disabled]:opacity-50", className),
  checked: checked,
  "x-file-name": "dropdown-menu",
  "x-line-number": "75",
  "x-column": "2",
  "x-component": "CheckboxItem",
  "x-id": "dropdown-menu_75_2",
  "x-dynamic": "true",
  "x-source-type": "prop",
  "x-source-var": "children",
  "x-source-editable": "false",
  ...props,
  children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_6__.jsxDEV)("span", {
    className: "absolute left-2 flex h-3.5 w-3.5 items-center justify-center",
    "x-file-name": "dropdown-menu",
    "x-line-number": "83",
    "x-column": "4",
    "x-component": "span",
    "x-id": "dropdown-menu_83_4",
    "x-dynamic": "false",
    children: /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_6__.jsxDEV)(_radix_ui_react_dropdown_menu__WEBPACK_IMPORTED_MODULE_1__.ItemIndicator, {
      "x-file-name": "dropdown-menu",
      "x-line-number": "84",
      "x-column": "6",
      "x-component": "ItemIndicator",
      "x-id": "dropdown-menu_84_6",
      "x-dynamic": "false",
      children: /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_6__.jsxDEV)(lucide_react__WEBPACK_IMPORTED_MODULE_2__["default"], {
        className: "h-4 w-4"
      }, void 0, false, {
        fileName: _jsxFileName,
        lineNumber: 85,
        columnNumber: 9
      }, undefined)
    }, void 0, false, {
      fileName: _jsxFileName,
      lineNumber: 84,
      columnNumber: 7
    }, undefined)
  }, void 0, false, {
    fileName: _jsxFileName,
    lineNumber: 83,
    columnNumber: 5
  }, undefined), children]
}, void 0, true, {
  fileName: _jsxFileName,
  lineNumber: 75,
  columnNumber: 3
}, undefined));
_c0 = DropdownMenuCheckboxItem;
DropdownMenuCheckboxItem.displayName = _radix_ui_react_dropdown_menu__WEBPACK_IMPORTED_MODULE_1__.CheckboxItem.displayName;
const DropdownMenuRadioItem = /*#__PURE__*/react__WEBPACK_IMPORTED_MODULE_0__.forwardRef(_c1 = ({
  className,
  children,
  ...props
}, ref) => /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_6__.jsxDEV)(_radix_ui_react_dropdown_menu__WEBPACK_IMPORTED_MODULE_1__.RadioItem, {
  ref: ref,
  className: (0,_lib_utils__WEBPACK_IMPORTED_MODULE_5__.cn)("relative flex cursor-default select-none items-center rounded-sm py-1.5 pl-8 pr-2 text-sm outline-none transition-colors focus:bg-accent focus:text-accent-foreground data-[disabled]:pointer-events-none data-[disabled]:opacity-50", className),
  "x-file-name": "dropdown-menu",
  "x-line-number": "95",
  "x-column": "2",
  "x-component": "RadioItem",
  "x-id": "dropdown-menu_95_2",
  "x-dynamic": "true",
  "x-source-type": "prop",
  "x-source-var": "children",
  "x-source-editable": "false",
  ...props,
  children: [/*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_6__.jsxDEV)("span", {
    className: "absolute left-2 flex h-3.5 w-3.5 items-center justify-center",
    "x-file-name": "dropdown-menu",
    "x-line-number": "102",
    "x-column": "4",
    "x-component": "span",
    "x-id": "dropdown-menu_102_4",
    "x-dynamic": "false",
    children: /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_6__.jsxDEV)(_radix_ui_react_dropdown_menu__WEBPACK_IMPORTED_MODULE_1__.ItemIndicator, {
      "x-file-name": "dropdown-menu",
      "x-line-number": "103",
      "x-column": "6",
      "x-component": "ItemIndicator",
      "x-id": "dropdown-menu_103_6",
      "x-dynamic": "false",
      children: /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_6__.jsxDEV)(lucide_react__WEBPACK_IMPORTED_MODULE_4__["default"], {
        className: "h-2 w-2 fill-current",
        "x-file-name": "dropdown-menu",
        "x-line-number": "104",
        "x-column": "8",
        "x-component": "Circle",
        "x-id": "dropdown-menu_104_8",
        "x-dynamic": "false"
      }, void 0, false, {
        fileName: _jsxFileName,
        lineNumber: 104,
        columnNumber: 9
      }, undefined)
    }, void 0, false, {
      fileName: _jsxFileName,
      lineNumber: 103,
      columnNumber: 7
    }, undefined)
  }, void 0, false, {
    fileName: _jsxFileName,
    lineNumber: 102,
    columnNumber: 5
  }, undefined), children]
}, void 0, true, {
  fileName: _jsxFileName,
  lineNumber: 95,
  columnNumber: 3
}, undefined));
_c10 = DropdownMenuRadioItem;
DropdownMenuRadioItem.displayName = _radix_ui_react_dropdown_menu__WEBPACK_IMPORTED_MODULE_1__.RadioItem.displayName;
const DropdownMenuLabel = /*#__PURE__*/react__WEBPACK_IMPORTED_MODULE_0__.forwardRef(_c11 = ({
  className,
  inset,
  ...props
}, ref) => /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_6__.jsxDEV)(_radix_ui_react_dropdown_menu__WEBPACK_IMPORTED_MODULE_1__.Label, {
  ref: ref,
  className: (0,_lib_utils__WEBPACK_IMPORTED_MODULE_5__.cn)("px-2 py-1.5 text-sm font-semibold", inset && "pl-8", className),
  "x-file-name": "dropdown-menu",
  "x-line-number": "113",
  "x-column": "2",
  "x-component": "Label",
  "x-id": "dropdown-menu_113_2",
  "x-dynamic": "true",
  ...props
}, void 0, false, {
  fileName: _jsxFileName,
  lineNumber: 113,
  columnNumber: 3
}, undefined));
_c12 = DropdownMenuLabel;
DropdownMenuLabel.displayName = _radix_ui_react_dropdown_menu__WEBPACK_IMPORTED_MODULE_1__.Label.displayName;
const DropdownMenuSeparator = /*#__PURE__*/react__WEBPACK_IMPORTED_MODULE_0__.forwardRef(_c13 = ({
  className,
  ...props
}, ref) => /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_6__.jsxDEV)(_radix_ui_react_dropdown_menu__WEBPACK_IMPORTED_MODULE_1__.Separator, {
  ref: ref,
  className: (0,_lib_utils__WEBPACK_IMPORTED_MODULE_5__.cn)("-mx-1 my-1 h-px bg-muted", className),
  "x-file-name": "dropdown-menu",
  "x-line-number": "121",
  "x-column": "2",
  "x-component": "Separator",
  "x-id": "dropdown-menu_121_2",
  "x-dynamic": "true",
  ...props
}, void 0, false, {
  fileName: _jsxFileName,
  lineNumber: 121,
  columnNumber: 3
}, undefined));
_c14 = DropdownMenuSeparator;
DropdownMenuSeparator.displayName = _radix_ui_react_dropdown_menu__WEBPACK_IMPORTED_MODULE_1__.Separator.displayName;
const DropdownMenuShortcut = ({
  className,
  ...props
}) => {
  return /*#__PURE__*/(0,react_jsx_dev_runtime__WEBPACK_IMPORTED_MODULE_6__.jsxDEV)("span", {
    className: (0,_lib_utils__WEBPACK_IMPORTED_MODULE_5__.cn)("ml-auto text-xs tracking-widest opacity-60", className),
    "x-file-name": "dropdown-menu",
    "x-line-number": "133",
    "x-column": "4",
    "x-component": "span",
    "x-id": "dropdown-menu_133_4",
    "x-dynamic": "true",
    ...props
  }, void 0, false, {
    fileName: _jsxFileName,
    lineNumber: 133,
    columnNumber: 5
  }, undefined);
};
_c15 = DropdownMenuShortcut;
DropdownMenuShortcut.displayName = "DropdownMenuShortcut";

var _c, _c2, _c3, _c4, _c5, _c6, _c7, _c8, _c9, _c0, _c1, _c10, _c11, _c12, _c13, _c14, _c15;
__webpack_require__.$Refresh$.register(_c, "DropdownMenuSubTrigger$React.forwardRef");
__webpack_require__.$Refresh$.register(_c2, "DropdownMenuSubTrigger");
__webpack_require__.$Refresh$.register(_c3, "DropdownMenuSubContent$React.forwardRef");
__webpack_require__.$Refresh$.register(_c4, "DropdownMenuSubContent");
__webpack_require__.$Refresh$.register(_c5, "DropdownMenuContent$React.forwardRef");
__webpack_require__.$Refresh$.register(_c6, "DropdownMenuContent");
__webpack_require__.$Refresh$.register(_c7, "DropdownMenuItem$React.forwardRef");
__webpack_require__.$Refresh$.register(_c8, "DropdownMenuItem");
__webpack_require__.$Refresh$.register(_c9, "DropdownMenuCheckboxItem$React.forwardRef");
__webpack_require__.$Refresh$.register(_c0, "DropdownMenuCheckboxItem");
__webpack_require__.$Refresh$.register(_c1, "DropdownMenuRadioItem$React.forwardRef");
__webpack_require__.$Refresh$.register(_c10, "DropdownMenuRadioItem");
__webpack_require__.$Refresh$.register(_c11, "DropdownMenuLabel$React.forwardRef");
__webpack_require__.$Refresh$.register(_c12, "DropdownMenuLabel");
__webpack_require__.$Refresh$.register(_c13, "DropdownMenuSeparator$React.forwardRef");
__webpack_require__.$Refresh$.register(_c14, "DropdownMenuSeparator");
__webpack_require__.$Refresh$.register(_c15, "DropdownMenuShortcut");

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
