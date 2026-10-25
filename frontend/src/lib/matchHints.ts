/** Whether "is this the same product?" suggestions are shown. Kept in this browser only; the Settings -> Product matching page turns them back on. */
const KEY = "ph_match_hints_off";

export function matchHintsEnabled(): boolean {
  try {
    return localStorage.getItem(KEY) !== "1";
  } catch {
    return true;
  }
}

export function setMatchHintsEnabled(on: boolean): void {
  try {
    if (on) localStorage.removeItem(KEY);
    else localStorage.setItem(KEY, "1");
  } catch {
    /* storage blocked: the preference just lasts until the page is closed */
  }
}
