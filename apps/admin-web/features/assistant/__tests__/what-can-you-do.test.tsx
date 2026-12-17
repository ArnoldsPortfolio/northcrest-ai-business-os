import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { WHAT_CAN_YOU_DO, WhatCanYouDo } from "../components/WhatCanYouDo";

describe("What can you do tile", () => {
  it("shows the question and can be switched off while a reply is coming", () => {
    const on = renderToStaticMarkup(<WhatCanYouDo disabled={false} onAsk={() => undefined} />);
    expect(on).toContain(WHAT_CAN_YOU_DO);
    expect(on).not.toContain(`disabled=""`);
    expect(renderToStaticMarkup(<WhatCanYouDo disabled onAsk={() => undefined} />)).toContain(`disabled=""`);
  });
});
