"""Bodies of the S9 Customer endpoints (ui.md § Edit Mode: Add Customer, Move; § Rejection
banner: the move-to-nearest fix).

Coded values are the spec's own words and the Golongan Tarif is its code; `db/` checks them.
"""

from datetime import date
from typing import Literal

from ninja import Schema

from endpoints.analysis import AnalysisCustomer, AnalysisPipeRef
from endpoints.edit_schemas import ChangeSet, CustomerFeature
from endpoints.save_schemas import PipeChanges


class CustomerAttributes(Schema):
    """A Customer's attributes as the form edits them (schema.md § Customer)."""

    nomor_sambungan: str | None = None
    name: str | None = None
    address: str | None = None
    golongan_tarif: str | None = None
    customer_status: str | None = None
    connection_date: date | None = None
    meter_serial: str | None = None
    meter_size: str | None = None
    meter_brand: str | None = None
    meter_installation_year: int | None = None
    pipe_id: int | None = None
    legacy_code: str | None = None
    notes: str | None = None


class NewCustomer(Schema):
    """Add Customer: its attributes (Nomor Sambungan, Customer Status and Pipe required) and the
    `point` ([lon, lat]) of its meter."""

    attributes: CustomerAttributes
    point: tuple[float, float]


class CustomerPatch(Schema):
    """Save a Customer: `version` as the client saw it, the changed attributes (`pipe_id` is
    Reassign) and/or the `point` ([lon, lat]) it moves to; a moved Customer keeps its Pipe."""

    version: int
    attributes: CustomerAttributes | None = None
    point: tuple[float, float] | None = None


class CustomerCollection(Schema):
    type: Literal["FeatureCollection"]
    features: list[CustomerFeature]


class NearestPipe(Schema):
    """The eligible Pipe (Distribution or Service, In Service) nearest a point."""

    pipe_id: int
    asset_code: str
    distance_m: float


class MovedCustomer(AnalysisCustomer):
    """A Customer the fix moved: `pipe` is its new Pipe, `from_pipe` the one it left."""

    from_pipe: AnalysisPipeRef
    distance_m: float


class RetryDelete(Schema):
    """Retry deleting the Pipe (after PIPE_HAS_CUSTOMERS)."""

    operation: Literal["deletePipe"]
    version: int


class RetryUpdate(Schema):
    """Retry saving the Pipe's attributes (after PIPE_HAS_ACTIVE_CUSTOMERS)."""

    operation: Literal["updatePipe"]
    version: int
    attributes: PipeChanges


class MoveToNearest(Schema):
    """Move every Customer on Pipe `pipe_id` to the nearest eligible Pipe, then `retry` the
    rejected operation on that Pipe, all in one transaction."""

    pipe_id: int
    retry: RetryDelete | RetryUpdate


class MovedAndRetried(Schema):
    """The moved Customers (the *Moved Customers* tab), and the change sets of the move and of
    the retried operation, to apply in that order."""

    moved: list[MovedCustomer]
    move: ChangeSet
    retry: ChangeSet
