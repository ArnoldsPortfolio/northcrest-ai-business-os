export type CatalogNode = {
  id: string;
  name: string;
  department: string;
  summary: string;
  runnable: boolean;
  version: string;
  config_schema?: {
    properties?: Record<string, { type?: string; default?: string | number | boolean }>;
  };
};

export type PaletteItem = CatalogNode & { enabled: boolean; badge: "Ready" | "Coming soon" };

export type ConfigField = { key: string; type: string; label: string };

export function paletteItems(nodes: CatalogNode[]): PaletteItem[] {
  return nodes.map((node) => ({
    ...node,
    enabled: node.runnable,
    badge: node.runnable ? "Ready" : "Coming soon",
  }));
}

export function configFields(schema: CatalogNode["config_schema"]): ConfigField[] {
  const properties = schema?.properties ?? {};
  return Object.keys(properties).map((key) => ({
    key,
    type: properties[key]?.type ?? "string",
    label: key.replaceAll("_", " "),
  }));
}

export const SAMPLE_LEAD = {
  source: "web_form",
  name: "Casey Nguyen",
  contact: { phone: "7025550188", email: "casey.nguyen@example.com" },
  message: "The AC is warm",
  service_requested: "cooling",
};
