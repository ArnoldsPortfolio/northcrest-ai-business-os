"""Server-side quote pricing. The agent supplies sku and quantity only."""

from dataclasses import dataclass

from northcrest_contracts.commands import PriceQuote


@dataclass(frozen=True)
class CatalogItem:
    sku: str
    unit_price_cents: int
    unit_cost_cents: int
    qty_min: int
    qty_max: int


@dataclass(frozen=True)
class PricedLine:
    sku: str
    qty: int
    unit_price_cents: int
    unit_cost_cents: int


@dataclass(frozen=True)
class PricedQuote:
    lines: tuple[PricedLine, ...]
    total_cents: int
    cost_cents: int
    margin_bps: int
    unknown_sku: bool
    qty_out_of_bounds: bool
    below_floor: bool
    over_threshold: bool


class QuotePricer:
    def __init__(self, catalog: dict[str, CatalogItem]) -> None:
        self._catalog = catalog

    def price(self, command: PriceQuote) -> PricedQuote:
        lines, unknown, out_of_bounds = self._lines(command)
        total = sum(line.unit_price_cents * line.qty for line in lines)
        cost = sum(line.unit_cost_cents * line.qty for line in lines)
        margin = self._margin_bps(total, cost)
        below = (not unknown) and margin < command.margin_floor_bps
        over = (not unknown) and total > command.approval_threshold_cents
        return PricedQuote(
            lines=tuple(lines),
            total_cents=total,
            cost_cents=cost,
            margin_bps=margin,
            unknown_sku=unknown,
            qty_out_of_bounds=out_of_bounds,
            below_floor=below,
            over_threshold=over,
        )

    def _lines(self, command: PriceQuote) -> tuple[list[PricedLine], bool, bool]:
        lines: list[PricedLine] = []
        unknown = False
        out_of_bounds = False
        for request in command.lines:
            item = self._catalog.get(request.sku)
            if item is None:
                unknown = True
                continue
            if request.qty < item.qty_min or request.qty > item.qty_max:
                out_of_bounds = True
                continue
            lines.append(
                PricedLine(
                    sku=item.sku,
                    qty=request.qty,
                    unit_price_cents=item.unit_price_cents,
                    unit_cost_cents=item.unit_cost_cents,
                )
            )
        return lines, unknown, out_of_bounds

    def _margin_bps(self, total: int, cost: int) -> int:
        if total <= 0:
            return 0
        return int((total - cost) * 10_000 / total)
