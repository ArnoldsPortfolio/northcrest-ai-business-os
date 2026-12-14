/** Desk sign-in starts blank. Seed credentials stay on the server. */

export type LoginFields = {
  email: string;
  password: string;
};

export function blankLoginFields(): LoginFields {
  return { email: "", password: "" };
}
