import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from hunter.config import Filters
from hunter.filters import amenity_match, hard_match
from hunter.listing import Listing
from hunter.notify import format_listing

FILTERS = Filters(
    city="novi sad",
    structures=["garsonjera", "jednosoban", "jednoiposoban", "dvosoban"],
    min_rent_eur=200,
    max_rent_eur=320,
    neighborhoods=[
        "liman",
        "telep",
        "podbara",
        "salajka",
        "centar",
        "detelinara",
        "bistrica",
        "novo naselje",
        "adamovicevo",
        "avijacija",
        "avijaticarsko",
        "sajmiste",
        "rotkvarija",
    ],
    required=["namesten"],
)


def listing(**overrides) -> Listing:
    data = dict(
        site="fourzida",
        id="1",
        url="https://www.4zida.rs/izdavanje-stanova/liman-3-novi-sad/jednosoban-stan/abc",
        price_eur=300,
        structure="jednosoban",
        city="novi sad",
        text="novi sad Liman 3 jednosoban Namešteno",
        address="Bulevar",
    )
    data.update(overrides)
    return Listing(**data)


def main() -> None:
    assert hard_match(listing(), FILTERS)
    assert amenity_match(listing(), FILTERS)
    assert hard_match(listing(price_eur=200), FILTERS)
    assert hard_match(listing(price_eur=320), FILTERS)
    assert not hard_match(listing(price_eur=199), FILTERS)
    assert not hard_match(listing(price_eur=321), FILTERS)
    assert hard_match(
        listing(
            structure="dvosoban",
            text="novi sad Nova Detelinara dvosoban",
            url="https://x/nova-detelinara/dvosoban-stan/abc",
        ),
        FILTERS,
    )
    assert hard_match(
        listing(
            text="novi sad Avijatičarsko naselje jednosoban",
            url="https://x/avijaticarsko-naselje/jednosoban-stan/abc",
        ),
        FILTERS,
    )
    assert hard_match(
        listing(
            text="novi sad Sajmište jednoiposoban",
            structure="jednoiposoban",
            url="https://x/sajmiste/jednoiposoban-stan/abc",
        ),
        FILTERS,
    )
    assert not hard_match(
        listing(
            text="novi sad Grbavica jednosoban",
            url="https://x/grbavica/jednosoban-stan/abc",
        ),
        FILTERS,
    )
    assert hard_match(
        listing(
            structure="garsonjera",
            text="novi sad Liman 3 garsonjera Namešteno",
            url="https://x/liman-3/garsonjera",
        ),
        FILTERS,
    )
    assert not hard_match(
        listing(
            structure="trosoban",
            text="novi sad Liman 3 trosoban Namešteno",
            url="https://x/liman-3/trosoban",
        ),
        FILTERS,
    )
    assert not amenity_match(listing(text="novi sad Liman 3 jednosoban Polunamešteno"), FILTERS)
    assert not amenity_match(listing(text="novi sad Liman 3 jednosoban Nenamešteno"), FILTERS)
    assert not amenity_match(listing(text="novi sad Liman 3 jednosoban Prazno"), FILTERS)
    opt_filters = Filters(
        city="novi sad",
        structures=["jednosoban"],
        max_rent_eur=250,
        neighborhoods=["grbavica"],
        required=["namesten", "klima", "optika"],
    )
    assert amenity_match(listing(text="novi sad Grbavica jednosoban Namešteno klima optički internet"), opt_filters)
    assert amenity_match(listing(text="novi sad Grbavica jednosoban Namešteno klima optika"), opt_filters)
    assert not amenity_match(listing(text="novi sad Grbavica jednosoban Namešteno klima"), opt_filters)
    assert not hard_match(
        listing(structure="jednoiposoban", address="Izdajem garsonjeru Grbavica", url="https://x/izdajem-garsonjeru-grbavica", price_eur=250),
        opt_filters,
    )

    msg = format_listing(listing(), FILTERS.neighborhoods)
    assert msg.splitlines() == [
        "Jednosoban",
        "300 EUR",
        "Liman — Bulevar",
        "https://www.4zida.rs/izdavanje-stanova/liman-3-novi-sad/jednosoban-stan/abc",
    ], msg
    print("ok")


if __name__ == "__main__":
    main()
