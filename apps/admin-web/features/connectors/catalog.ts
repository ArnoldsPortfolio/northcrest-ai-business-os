/** MCP connectors offered to a company. Status is "available" until a connection flow exists. */
export type ConnectorCategory = "Sales and CRM" | "Calls and meetings" | "Work and docs" | "Marketing and data";

export type Connector = {
  id: string;
  name: string;
  category: ConnectorCategory;
  unlocks: string;
};

export const CONNECTORS: readonly Connector[] = [
  { id: "hubspot", name: "HubSpot", category: "Sales and CRM", unlocks: "Contacts, companies and deals" },
  { id: "salesforce", name: "Salesforce", category: "Sales and CRM", unlocks: "Accounts, opportunities and reports" },
  { id: "close", name: "Close", category: "Sales and CRM", unlocks: "Leads, calls and follow-up tasks" },
  { id: "apollo", name: "Apollo", category: "Sales and CRM", unlocks: "Prospecting and lead enrichment" },
  { id: "clay", name: "Clay", category: "Sales and CRM", unlocks: "Lead research and enrichment tables" },
  { id: "zoominfo", name: "ZoomInfo", category: "Sales and CRM", unlocks: "Company and contact data" },
  { id: "lusha", name: "Lusha", category: "Sales and CRM", unlocks: "Contact details and buying groups" },
  { id: "crunchbase", name: "Crunchbase", category: "Sales and CRM", unlocks: "Company funding and news" },
  { id: "outreach", name: "Outreach", category: "Sales and CRM", unlocks: "Email sequences and replies" },
  { id: "gong", name: "Gong", category: "Calls and meetings", unlocks: "Call recordings and deal signals" },
  { id: "fireflies", name: "Fireflies", category: "Calls and meetings", unlocks: "Meeting transcripts and notes" },
  { id: "otter", name: "Otter.ai", category: "Calls and meetings", unlocks: "Meeting transcripts and summaries" },
  { id: "zoom", name: "Zoom", category: "Calls and meetings", unlocks: "Meetings and recordings" },
  { id: "calendly", name: "Calendly", category: "Calls and meetings", unlocks: "Booked meetings and availability" },
  { id: "google-calendar", name: "Google Calendar", category: "Calls and meetings", unlocks: "Events and free time" },
  { id: "microsoft-365", name: "Microsoft 365", category: "Work and docs", unlocks: "Outlook mail, calendar and files" },
  { id: "google-drive", name: "Google Drive", category: "Work and docs", unlocks: "Files and shared drives" },
  { id: "slack", name: "Slack", category: "Work and docs", unlocks: "Team messages and channels" },
  { id: "notion", name: "Notion", category: "Work and docs", unlocks: "Pages and databases" },
  { id: "asana", name: "Asana", category: "Work and docs", unlocks: "Projects and tasks" },
  { id: "monday", name: "monday.com", category: "Work and docs", unlocks: "Boards and items" },
  { id: "atlassian", name: "Atlassian", category: "Work and docs", unlocks: "Jira issues and Confluence pages" },
  { id: "linear", name: "Linear", category: "Work and docs", unlocks: "Issues and projects" },
  { id: "intercom", name: "Intercom", category: "Work and docs", unlocks: "Customer conversations" },
  { id: "figma", name: "Figma", category: "Work and docs", unlocks: "Designs and components" },
  { id: "canva", name: "Canva", category: "Marketing and data", unlocks: "Designs and brand assets" },
  { id: "klaviyo", name: "Klaviyo", category: "Marketing and data", unlocks: "Email and SMS campaigns" },
  { id: "ahrefs", name: "Ahrefs", category: "Marketing and data", unlocks: "Search rankings and backlinks" },
  { id: "amplitude", name: "Amplitude", category: "Marketing and data", unlocks: "Product usage analytics" },
  { id: "supermetrics", name: "Supermetrics", category: "Marketing and data", unlocks: "Ad and marketing metrics" },
  { id: "similarweb", name: "Similarweb", category: "Marketing and data", unlocks: "Website traffic data" },
];

export const CATEGORIES: readonly ConnectorCategory[] = ["Sales and CRM", "Calls and meetings", "Work and docs", "Marketing and data"];

/** Case-insensitive match on name, category or what it unlocks. An empty query keeps everything. */
export function filterConnectors(query: string, list: readonly Connector[] = CONNECTORS): Connector[] {
  const needle = query.trim().toLowerCase();
  if (!needle) return [...list];
  return list.filter((item) => `${item.name} ${item.category} ${item.unlocks}`.toLowerCase().includes(needle));
}
