const KEY = "northcrest.sidebar.collapsed";

export function readCollapsed(storage: Pick<Storage, "getItem">): boolean {
  return storage.getItem(KEY) === "1";
}

export function writeCollapsed(storage: Pick<Storage, "setItem">, collapsed: boolean): void {
  storage.setItem(KEY, collapsed ? "1" : "0");
}
