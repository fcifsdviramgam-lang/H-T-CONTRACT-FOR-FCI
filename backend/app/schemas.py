from datetime import date, datetime
from decimal import Decimal
from typing import Optional, List, Any, Literal
from pydantic import BaseModel, Field, field_validator, model_validator


class PasswordInput(BaseModel):
    @field_validator('temporary_password', 'new_password', 'new_temporary_password', check_fields=False)
    @classmethod
    def validate_password_bytes(cls, value: str) -> str:
        if len(value.encode('utf-8')) > 72:
            raise ValueError('Password must be at most 72 UTF-8 bytes.')
        return value


# ---- Auth & Users ----
class LoginRequest(BaseModel):
    username: str = Field(min_length=2, max_length=64)
    password: str = Field(min_length=4, max_length=128)


class ChangePasswordRequest(PasswordInput):
    current_password: str = Field(min_length=4, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class UserLocationInput(BaseModel):
    depot_id: Optional[int] = None
    railway_siding_id: Optional[int] = None
    location_label: Optional[str] = None


class UserCreate(PasswordInput):
    username: str = Field(min_length=3, max_length=64)
    full_name: str = Field(min_length=2, max_length=150)
    email: Optional[str] = None
    phone: Optional[str] = None
    temporary_password: str = Field(min_length=8, max_length=128)
    role_code: str = Field(default="FIELD_USER")
    module_permissions: List[str] = Field(default_factory=lambda: ["dashboard", "receipt", "issue", "labour", "truck"])
    locations: List[UserLocationInput] = Field(default_factory=list)


class UserUpdate(BaseModel):
    full_name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    status: Optional[str] = None  # ACTIVE, INACTIVE, SUSPENDED
    module_permissions: Optional[List[str]] = None
    locations: Optional[List[UserLocationInput]] = None
    preferred_language: Optional[str] = None


class AdminResetPasswordRequest(PasswordInput):
    new_temporary_password: str = Field(min_length=8, max_length=128)
    must_change_password: bool = True


# ---- Master Data ----
class DepotCreate(BaseModel):
    code: str
    name: str
    district: Optional[str] = None
    state: Optional[str] = None
    address: Optional[str] = None


class RailwaySidingCreate(BaseModel):
    code: str
    name: str
    station_name: str
    depot_id: int


class RailwaySidingDepotUpdate(BaseModel):
    depot_id: int


class GodownCreate(BaseModel):
    depot_id: int
    godown_number: str
    capacity_mt: Optional[Decimal] = None


class CommodityCreate(BaseModel):
    code: str
    name: str
    default_bag_weight_kg: Decimal = Decimal("50.000")


class ContractorCreate(BaseModel):
    code: str
    name: str
    gstin: Optional[str] = None
    pan: Optional[str] = None
    contact_person: Optional[str] = None
    contact_phone: Optional[str] = None
    address: Optional[str] = None


class ActivityTypeCreate(BaseModel):
    code: str
    name: str
    name_hi: Optional[str] = None
    category: str = "BOTH"
    is_composite: bool = False
    excludes_activity_codes: List[str] = Field(default_factory=list)
    default_billable: bool = False


# ---- Contracts & Rates ----
class ContractCreate(BaseModel):
    contract_number: str
    contractor_id: int
    contract_type: str = "HTC"
    depot_id: Optional[int] = None
    railway_siding_id: Optional[int] = None
    commencement_date: date
    expiry_date: date
    tender_reference: Optional[str] = None
    work_order_reference: Optional[str] = None
    sor_percentage_modifier: Decimal = Field(default=Decimal('0'), ge=-100)
    default_gst_percent: Decimal = Field(default=Decimal('0'), ge=0, le=100)
    default_tds_percent: Decimal = Field(default=Decimal('0'), ge=0, le=100)
    rounding_rule: Literal['NEAREST_PAISA', 'NEAREST_RUPEE', 'FLOOR_RUPEE'] = "NEAREST_PAISA"
    authorized_deductions_config: List[dict] = Field(default_factory=list)
    amendments_notes: Optional[str] = None


class ContractRateCreate(BaseModel):
    contract_id: int
    activity_type_id: int
    schedule_item_number: str
    description: str
    unit_of_measurement: Literal['PER_BAG', 'PER_100_BAGS', 'PER_1000_BAGS', 'PER_QUINTAL', 'PER_MT', 'PER_MT_KM', 'PER_TRUCK', 'PER_TRIP', 'PER_WAGON', 'CUSTOM']
    rate_mode: Literal['FIXED', 'SOR_PERCENT'] = "FIXED"
    base_rate: Decimal = Field(ge=0)
    sor_percent_adjustment: Decimal = Field(default=Decimal('0'), ge=-100)
    effective_from: date
    effective_to: Optional[date] = None
    is_billable: bool = True
    allow_with_composite: bool = False

    @model_validator(mode='after')
    def valid_period(self):
        if self.effective_to is not None and self.effective_to < self.effective_from:
            raise ValueError('Rate end date cannot precede its start date.')
        return self


class ContractRateRevise(BaseModel):
    new_base_rate: Decimal = Field(ge=0)
    sor_percent_adjustment: Decimal = Field(default=Decimal('0'), ge=-100)
    effective_from: date
    reason: str = Field(min_length=3)


# ---- Operations, Rakes, Wagons ----
class OperationCreate(BaseModel):
    operation_kind: str  # RECEIPT, ISSUE
    operation_subtype: str
    operation_date: date
    expiry_date: Optional[date] = None
    depot_id: int
    railway_siding_id: Optional[int] = None
    contractor_id: int
    contract_id: int
    commodity_id: int
    variety: Optional[str] = Field(default=None, max_length=80)
    crop_year: Optional[str] = Field(default=None, max_length=20)
    consignor: Optional[str] = Field(default=None, max_length=150)
    consignee: Optional[str] = Field(default=None, max_length=150)
    destination: Optional[str] = Field(default=None, max_length=150)
    railway_receipt_number: Optional[str] = Field(default=None, max_length=80)
    movement_order_number: Optional[str] = Field(default=None, max_length=80)
    release_order_number: Optional[str] = Field(default=None, max_length=80)
    rake_number: Optional[str] = Field(default=None, max_length=80)
    railway_station: Optional[str] = Field(default=None, max_length=150)
    placement_datetime: Optional[datetime] = None
    planned_wagons: int = Field(default=0, ge=0, le=2147483647)
    planned_trucks: int = Field(default=0, ge=0, le=2147483647)
    expected_bags: int = Field(default=0, ge=0, le=2147483647)
    expected_weight_mt: Decimal = Field(default=Decimal("0.00000"), ge=0, max_digits=15, decimal_places=5)
    remarks: Optional[str] = Field(default=None, max_length=2500)
    idempotency_key: Optional[str] = None

    @model_validator(mode='after')
    def validate_expiry_date(self):
        if self.expiry_date is not None and self.expiry_date < self.operation_date:
            raise ValueError('Expiry date cannot be before the operation date.')
        return self


class WagonCreate(BaseModel):
    operation_id: int
    rake_id: Optional[int] = None
    wagon_number: str = Field(min_length=2, max_length=40)
    wagon_type: Optional[str] = "BCN"
    commodity_id: int
    expected_bags: int = Field(ge=0)
    expected_weight_mt: Decimal = Field(default=Decimal("0.0000"), ge=0)
    remarks: Optional[str] = None


class WagonUpdate(BaseModel):
    expected_version: int = Field(ge=1)
    actual_bags: Optional[int] = Field(default=None, ge=0)
    actual_weight_mt: Optional[Decimal] = Field(default=None, ge=0)
    damaged_bags: Optional[int] = Field(default=None, ge=0)
    start_time: Optional[datetime] = None
    completion_time: Optional[datetime] = None
    status: Optional[str] = None
    remarks: Optional[str] = None


# ---- Labour & Gangs ----
class LabourerCreate(BaseModel):
    labour_code: str
    full_name: str
    contractor_id: int
    mobile_number: Optional[str] = None
    category: str = "HANDLING_LABOUR"
    joining_date: Optional[date] = None
    current_gang_id: Optional[int] = None
    remarks: Optional[str] = None


class GangCreate(BaseModel):
    gang_code: str
    gang_name: str
    gang_leader_name: Optional[str] = None
    contractor_id: int
    assigned_depot_id: Optional[int] = None
    assigned_siding_id: Optional[int] = None
    total_labour_count: int = Field(default=0, ge=0)
    allow_subgroup_split: bool = False


class GangMemberTransfer(BaseModel):
    labourer_id: int
    target_gang_id: int
    is_temporary_transfer: bool = False
    remarks: Optional[str] = None


class AttendanceEntry(BaseModel):
    attendance_date: date
    shift: str = "DAY"
    labourer_id: int
    gang_id: Optional[int] = None
    status: str  # PRESENT, ABSENT, HALF_DAY
    in_time: Optional[datetime] = None
    out_time: Optional[datetime] = None
    overtime_hours: Decimal = Field(default=Decimal("0.00"), ge=0)
    remarks: Optional[str] = None


class BulkAttendanceRequest(BaseModel):
    attendance_date: date
    shift: str = "DAY"
    gang_id: int
    status: str = "PRESENT"
    in_time: Optional[datetime] = None
    out_time: Optional[datetime] = None
    remarks: Optional[str] = None


class GangAllocationCreate(BaseModel):
    operation_id: int
    gang_id: int
    subgroup_label: Optional[str] = None
    wagon_ids: List[int] = Field(default_factory=list)
    truck_ids: List[int] = Field(default_factory=list)
    godown_id: Optional[int] = None
    activity_type_id: int
    labour_count: int = Field(default=0, ge=0)
    planned_bags: int = Field(ge=0)
    actual_bags: int = Field(default=0, ge=0)
    start_time: Optional[datetime] = None
    completion_time: Optional[datetime] = None
    remarks: Optional[str] = None


# ---- Trucks & Trips ----
class TruckCreate(BaseModel):
    registration_number: str = Field(min_length=4, max_length=30)
    truck_type: Optional[str] = None
    capacity_mt: Optional[Decimal] = Field(default=None, ge=0)
    capacity_bags: Optional[int] = Field(default=None, ge=0)
    owner_transporter: Optional[str] = None
    driver_name: Optional[str] = None
    driver_contact: Optional[str] = None
    contractor_id: int
    document_validity_notes: Optional[str] = None
    remarks: Optional[str] = None

    @field_validator("registration_number")
    @classmethod
    def normalize_reg(cls, v: str) -> str:
        return v.strip().upper().replace(" ", "")


class TruckTripCreate(BaseModel):
    trip_date: date
    truck_id: int
    operation_id: int
    wagon_id: Optional[int] = None
    godown_id: Optional[int] = None
    commodity_id: int
    source_location: str
    destination_location: str
    bags_loaded: int = Field(default=0, ge=0)
    bags_unloaded: int = Field(default=0, ge=0)
    gross_weight_mt: Optional[Decimal] = Field(default=None, ge=0)
    tare_weight_mt: Optional[Decimal] = Field(default=None, ge=0)
    net_weight_mt: Optional[Decimal] = Field(default=None, ge=0)
    loading_gang_id: Optional[int] = None
    unloading_gang_id: Optional[int] = None
    arrival_time: Optional[datetime] = None
    loading_start_time: Optional[datetime] = None
    loading_completion_time: Optional[datetime] = None
    departure_time: Optional[datetime] = None
    destination_arrival_time: Optional[datetime] = None
    unloading_completion_time: Optional[datetime] = None
    trip_distance_km: Optional[Decimal] = Field(default=None, ge=0)
    status: str = "ASSIGNED"
    remarks: Optional[str] = None
    idempotency_key: Optional[str] = None


class TruckTripUpdate(BaseModel):
    bags_loaded: Optional[int] = Field(default=None, ge=0)
    bags_unloaded: Optional[int] = Field(default=None, ge=0)
    gross_weight_mt: Optional[Decimal] = Field(default=None, ge=0)
    tare_weight_mt: Optional[Decimal] = Field(default=None, ge=0)
    net_weight_mt: Optional[Decimal] = Field(default=None, ge=0)
    status: Optional[str] = None
    discrepancy_notes: Optional[str] = None
    remarks: Optional[str] = None


# ---- Universal Handling Transaction & Physical Movement ----
class HandlingTransactionCreate(BaseModel):
    operation_id: int
    transaction_date: date
    shift: str = "DAY"
    source_location: str
    destination_location: str
    wagon_id: Optional[int] = None
    truck_id: Optional[int] = None
    truck_trip_id: Optional[int] = None
    godown_id: Optional[int] = None
    stack_number: Optional[str] = None
    gang_id: Optional[int] = None
    labour_count: int = Field(default=0, ge=0)
    activity_type_id: int
    planned_bags: int = Field(default=0, ge=0)
    actual_bags: int = Field(ge=0)
    weight_mt: Optional[Decimal] = Field(default=None, ge=0)
    distance_km: Optional[Decimal] = Field(default=None, ge=0)
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    record_physical_movement: bool = False
    movement_source: Optional[str] = None  # WAGON or PLATFORM
    movement_destination: Optional[str] = None  # PLATFORM or TRUCK
    damaged_bags: int = Field(default=0, ge=0)
    remarks: Optional[str] = None
    idempotency_key: Optional[str] = None


class HandlingTransactionUpdate(BaseModel):
    expected_version: Optional[int] = Field(default=None, ge=1)
    actual_bags: Optional[int] = Field(default=None, ge=0)
    weight_mt: Optional[Decimal] = Field(default=None, ge=0)
    remarks: Optional[str] = None


class AuthorizedCorrectionRequest(BaseModel):
    actual_bags: int = Field(ge=0)
    weight_mt: Optional[Decimal] = Field(default=None, ge=0)
    remarks: Optional[str] = None
    reason: str = Field(min_length=5)


class ApprovalActionRequest(BaseModel):
    action: str  # SUBMITTED, VERIFIED, APPROVED, RETURNED, LOCKED
    remarks: Optional[str] = None


# ---- Workslips ----
class WorkslipGenerateRequest(BaseModel):
    workslip_date: date
    contractor_id: int
    contract_id: int
    depot_id: int
    railway_siding_id: Optional[int] = None
    operation_id: Optional[int] = None
    operation_kind: str = "COMBINED"
    period_from: Optional[date] = None
    period_to: Optional[date] = None
    transaction_ids: Optional[List[int]] = None
    partial_quantities: Optional[dict[int, int]] = None  # {txn_id: bags_to_include}
    remarks: Optional[str] = None
    idempotency_key: Optional[str] = None


class WorkslipStatusAction(BaseModel):
    status: str
    reason: Optional[str] = None


# ---- Bills ----
class BillGenerateRequest(BaseModel):
    bill_date: date
    bill_type: str = "REGULAR"
    contractor_id: int
    contract_id: int
    depot_id: int
    billing_period_from: date
    billing_period_to: date
    workslip_ids: List[int] = Field(min_length=1)
    gst_percent: Optional[Decimal] = Field(default=None, ge=0, le=100)
    tds_percent: Optional[Decimal] = Field(default=None, ge=0, le=100)
    other_statutory_deductions: Decimal = Field(default=Decimal("0.00"), ge=0)
    authorized_recoveries: Decimal = Field(default=Decimal("0.00"), ge=0)
    penalties: Decimal = Field(default=Decimal("0.00"), ge=0)
    previous_adjustments: Decimal = Decimal("0.00")
    remarks: Optional[str] = None
    idempotency_key: Optional[str] = None


class BillStatusAction(BaseModel):
    status: str
    reason: Optional[str] = None


class PaymentRecordRequest(BaseModel):
    payment_date: date
    amount: Decimal = Field(gt=0)
    payment_reference: str = Field(min_length=2)
    payment_mode: str = "NEFT/RTGS"
    remarks: Optional[str] = None


# ---- AI Query ----
class AIQueryRequest(BaseModel):
    question: str = Field(min_length=2, max_length=500)
