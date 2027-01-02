const KEY = "northcrest.sidebar.collapsed";

/** The sidebar starts open on desktop, with its labels, until the user collapses it. */
export function readCollapsed(storage: Pick<Storage, "getItem">): boolean {
  return storage.getItem(KEY) === "1";
}

export function writeCollapsed(storage: Pick<Storage, "setItem">, collapsed: boolean): void {
  storage.setItem(KEY, collapsed ? "1" : "0");
}

const AGENTS_KEY = "northcrest.sidebar.agents";

/** The agent list under Agents is open unless the user closed it. */
export function readAgentsOpen(storage: Pick<Storage, "getItem">): boolean {
  return storage.getItem(AGENTS_KEY) !== "0";
}

export function writeAgentsOpen(storage: Pick<Storage, "setItem">, open: boolean): void {
  storage.setItem(AGENTS_KEY, open ? "1" : "0");
}
