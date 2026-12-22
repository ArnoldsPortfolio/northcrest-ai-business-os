import { PLANS, comparisonGroups, priceAmount } from "../offer";

/** Modules and usage caps, one column per plan. */
export function ComparisonTable() {
  const groups = comparisonGroups();
  return (
    <section id="compare" className="scroll-mt-8 mt-20">
      <h2 className="display text-3xl tracking-tight">Compare</h2>
      <p className="mt-2 max-w-2xl text-base text-muted">Every module and every cap, on one grid.</p>
      <div className="mt-6 overflow-x-auto rounded-3xl glass-card">
        <table className="w-full min-w-[44rem] border-collapse text-left text-sm">
          <caption className="sr-only">North Crest plans, modules, and monthly usage caps</caption>
          <thead>
            <tr className="border-b border-line">
              <th scope="col" className="px-4 py-4 font-medium">
                <span className="sr-only">Feature</span>
              </th>
              {PLANS.map((plan) => (
                <th key={plan.id} scope="col" className="px-4 py-4 font-medium">
                  <span className="block">{plan.name}</span>
                  <span className="mt-1 block font-normal text-muted">{priceAmount(plan)}</span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {groups.flatMap((group) => [
              <tr key={`${group.id}-heading`}>
                <th scope="colgroup" colSpan={PLANS.length + 1} className="px-4 pb-2 pt-6 text-left text-sm font-medium text-muted">
                  {group.title}
                </th>
              </tr>,
              ...group.rows.map((row) => (
                <tr key={row.id} className="border-t border-line">
                  <th scope="row" className="whitespace-nowrap px-4 py-3 font-normal">
                    {row.label}
                  </th>
                  {row.cells.map((cell) => (
                    <td key={cell.planId} className={cell.text === "Not included" ? "px-4 py-3 text-muted" : "px-4 py-3"}>
                      {cell.text}
                    </td>
                  ))}
                </tr>
              )),
            ])}
          </tbody>
        </table>
      </div>
    </section>
  );
}
