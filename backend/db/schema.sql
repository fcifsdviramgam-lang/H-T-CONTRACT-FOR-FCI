-- H&T Contract of FCI - Normalized PostgreSQL 16 Schema
-- Generated directly from SQLAlchemy ORM metadata (Decimal/NUMERIC financial precision)
BEGIN;

CREATE TABLE commodities (
	id SERIAL NOT NULL, 
	code VARCHAR(40) NOT NULL, 
	name VARCHAR(120) NOT NULL, 
	default_bag_weight_kg NUMERIC(10, 3) NOT NULL, 
	is_active BOOLEAN NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (code)
);
CREATE INDEX ix_commodities_id ON commodities (id);

CREATE TABLE contractors (
	id SERIAL NOT NULL, 
	code VARCHAR(40) NOT NULL, 
	name VARCHAR(200) NOT NULL, 
	gstin VARCHAR(20), 
	pan VARCHAR(20), 
	contact_person VARCHAR(120), 
	contact_phone VARCHAR(20), 
	address TEXT, 
	is_active BOOLEAN NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (code)
);
CREATE INDEX ix_contractors_id ON contractors (id);

CREATE TABLE depots (
	id SERIAL NOT NULL, 
	code VARCHAR(40) NOT NULL, 
	name VARCHAR(150) NOT NULL, 
	district VARCHAR(100), 
	state VARCHAR(100), 
	address TEXT, 
	is_active BOOLEAN NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (code)
);
CREATE INDEX ix_depots_id ON depots (id);

CREATE TABLE handling_activity_types (
	id SERIAL NOT NULL, 
	code VARCHAR(60) NOT NULL, 
	name VARCHAR(150) NOT NULL, 
	name_hi VARCHAR(150), 
	category VARCHAR(30) NOT NULL, 
	is_composite BOOLEAN NOT NULL, 
	excludes_activity_codes JSON NOT NULL, 
	default_billable BOOLEAN NOT NULL, 
	is_active BOOLEAN NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (code)
);
CREATE INDEX ix_handling_activity_types_id ON handling_activity_types (id);

CREATE TABLE permissions (
	id SERIAL NOT NULL, 
	code VARCHAR(80) NOT NULL, 
	module_name VARCHAR(80) NOT NULL, 
	description TEXT, 
	PRIMARY KEY (id), 
	UNIQUE (code)
);
CREATE INDEX ix_permissions_id ON permissions (id);

CREATE TABLE roles (
	id SERIAL NOT NULL, 
	code VARCHAR(40) NOT NULL, 
	name VARCHAR(100) NOT NULL, 
	description TEXT, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (code)
);
CREATE INDEX ix_roles_id ON roles (id);

CREATE TABLE godowns (
	id SERIAL NOT NULL, 
	depot_id INTEGER NOT NULL, 
	godown_number VARCHAR(40) NOT NULL, 
	capacity_mt NUMERIC(14, 3), 
	is_active BOOLEAN NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_depot_godown_number UNIQUE (depot_id, godown_number), 
	FOREIGN KEY(depot_id) REFERENCES depots (id)
);
CREATE INDEX ix_godowns_depot_id ON godowns (depot_id);
CREATE INDEX ix_godowns_id ON godowns (id);

CREATE TABLE railway_sidings (
	id SERIAL NOT NULL, 
	code VARCHAR(40) NOT NULL, 
	name VARCHAR(150) NOT NULL, 
	station_name VARCHAR(150) NOT NULL, 
	depot_id INTEGER, 
	is_active BOOLEAN NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (code), 
	FOREIGN KEY(depot_id) REFERENCES depots (id)
);
CREATE INDEX ix_railway_sidings_id ON railway_sidings (id);

CREATE TABLE trucks (
	id SERIAL NOT NULL, 
	registration_number VARCHAR(30) NOT NULL, 
	truck_type VARCHAR(50), 
	capacity_mt NUMERIC(10, 3), 
	capacity_bags INTEGER, 
	owner_transporter VARCHAR(150), 
	driver_name VARCHAR(120), 
	driver_contact VARCHAR(20), 
	contractor_id INTEGER NOT NULL, 
	status VARCHAR(30) NOT NULL, 
	document_validity_notes TEXT, 
	is_active BOOLEAN NOT NULL, 
	remarks TEXT, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(contractor_id) REFERENCES contractors (id)
);
CREATE INDEX ix_trucks_contractor_id ON trucks (contractor_id);
CREATE INDEX ix_trucks_id ON trucks (id);
CREATE UNIQUE INDEX ix_trucks_registration_number ON trucks (registration_number);
CREATE INDEX ix_trucks_status ON trucks (status);

CREATE TABLE users (
	id SERIAL NOT NULL, 
	username VARCHAR(64) NOT NULL, 
	full_name VARCHAR(150) NOT NULL, 
	email VARCHAR(150), 
	phone VARCHAR(20), 
	password_hash VARCHAR(255) NOT NULL, 
	role_id INTEGER NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	must_change_password BOOLEAN NOT NULL, 
	module_permissions JSON NOT NULL, 
	preferred_language VARCHAR(10) NOT NULL, 
	last_login_at TIMESTAMP WITHOUT TIME ZONE, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (email), 
	FOREIGN KEY(role_id) REFERENCES roles (id)
);
CREATE INDEX ix_users_id ON users (id);
CREATE UNIQUE INDEX ix_users_username ON users (username);

CREATE TABLE app_settings (
	id SERIAL NOT NULL, 
	key VARCHAR(80) NOT NULL, 
	value TEXT NOT NULL, 
	description TEXT, 
	updated_by_id INTEGER, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (key), 
	FOREIGN KEY(updated_by_id) REFERENCES users (id)
);
CREATE INDEX ix_app_settings_id ON app_settings (id);

CREATE TABLE attachments (
	id SERIAL NOT NULL, 
	entity_type VARCHAR(50) NOT NULL, 
	entity_id INTEGER NOT NULL, 
	file_name VARCHAR(255) NOT NULL, 
	stored_path VARCHAR(500) NOT NULL, 
	mime_type VARCHAR(100) NOT NULL, 
	file_size_bytes INTEGER NOT NULL, 
	uploaded_by_id INTEGER NOT NULL, 
	uploaded_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(uploaded_by_id) REFERENCES users (id)
);
CREATE INDEX ix_attachments_entity_id ON attachments (entity_id);
CREATE INDEX ix_attachments_entity_type ON attachments (entity_type);
CREATE INDEX ix_attachments_id ON attachments (id);

CREATE TABLE audit_logs (
	id SERIAL NOT NULL, 
	user_id INTEGER, 
	username VARCHAR(64), 
	action VARCHAR(60) NOT NULL, 
	entity_type VARCHAR(60) NOT NULL, 
	entity_id VARCHAR(64), 
	previous_value JSON, 
	updated_value JSON, 
	reason TEXT, 
	ip_address VARCHAR(64), 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id)
);
CREATE INDEX ix_audit_logs_action ON audit_logs (action);
CREATE INDEX ix_audit_logs_created_at ON audit_logs (created_at);
CREATE INDEX ix_audit_logs_entity_type ON audit_logs (entity_type);
CREATE INDEX ix_audit_logs_id ON audit_logs (id);
CREATE INDEX ix_audit_logs_user_id ON audit_logs (user_id);

CREATE TABLE contracts (
	id SERIAL NOT NULL, 
	contract_number VARCHAR(80) NOT NULL, 
	contractor_id INTEGER NOT NULL, 
	contract_type VARCHAR(80) NOT NULL, 
	depot_id INTEGER, 
	railway_siding_id INTEGER, 
	commencement_date DATE NOT NULL, 
	expiry_date DATE NOT NULL, 
	tender_reference VARCHAR(120), 
	work_order_reference VARCHAR(120), 
	sor_percentage_modifier NUMERIC(8, 4) NOT NULL, 
	default_gst_percent NUMERIC(6, 3) NOT NULL, 
	default_tds_percent NUMERIC(6, 3) NOT NULL, 
	rounding_rule VARCHAR(30) NOT NULL, 
	authorized_deductions_config JSON NOT NULL, 
	amendments_notes TEXT, 
	is_active BOOLEAN NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(contractor_id) REFERENCES contractors (id), 
	FOREIGN KEY(depot_id) REFERENCES depots (id), 
	FOREIGN KEY(railway_siding_id) REFERENCES railway_sidings (id)
);
CREATE UNIQUE INDEX ix_contracts_contract_number ON contracts (contract_number);
CREATE INDEX ix_contracts_contractor_id ON contracts (contractor_id);
CREATE INDEX ix_contracts_id ON contracts (id);

CREATE TABLE labour_gangs (
	id SERIAL NOT NULL, 
	gang_code VARCHAR(40) NOT NULL, 
	gang_name VARCHAR(120) NOT NULL, 
	gang_leader_name VARCHAR(150), 
	contractor_id INTEGER NOT NULL, 
	assigned_depot_id INTEGER, 
	assigned_siding_id INTEGER, 
	total_labour_count INTEGER NOT NULL, 
	availability_status VARCHAR(30) NOT NULL, 
	allow_subgroup_split BOOLEAN NOT NULL, 
	is_active BOOLEAN NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(contractor_id) REFERENCES contractors (id), 
	FOREIGN KEY(assigned_depot_id) REFERENCES depots (id), 
	FOREIGN KEY(assigned_siding_id) REFERENCES railway_sidings (id)
);
CREATE INDEX ix_labour_gangs_contractor_id ON labour_gangs (contractor_id);
CREATE UNIQUE INDEX ix_labour_gangs_gang_code ON labour_gangs (gang_code);
CREATE INDEX ix_labour_gangs_id ON labour_gangs (id);

CREATE TABLE user_locations (
	id SERIAL NOT NULL, 
	user_id INTEGER NOT NULL, 
	depot_id INTEGER, 
	railway_siding_id INTEGER, 
	location_label VARCHAR(150), 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	FOREIGN KEY(depot_id) REFERENCES depots (id) ON DELETE CASCADE, 
	FOREIGN KEY(railway_siding_id) REFERENCES railway_sidings (id) ON DELETE CASCADE
);
CREATE INDEX ix_user_locations_id ON user_locations (id);
CREATE INDEX ix_user_locations_user_id ON user_locations (user_id);

CREATE TABLE bills (
	id SERIAL NOT NULL, 
	bill_number VARCHAR(60) NOT NULL, 
	bill_date DATE NOT NULL, 
	bill_type VARCHAR(40) NOT NULL, 
	contractor_id INTEGER NOT NULL, 
	contract_id INTEGER NOT NULL, 
	depot_id INTEGER NOT NULL, 
	billing_period_from DATE NOT NULL, 
	billing_period_to DATE NOT NULL, 
	gross_amount NUMERIC(16, 2) NOT NULL, 
	gst_percent NUMERIC(6, 3) NOT NULL, 
	gst_amount NUMERIC(16, 2) NOT NULL, 
	tds_percent NUMERIC(6, 3) NOT NULL, 
	tds_amount NUMERIC(16, 2) NOT NULL, 
	other_statutory_deductions NUMERIC(16, 2) NOT NULL, 
	authorized_recoveries NUMERIC(16, 2) NOT NULL, 
	penalties NUMERIC(16, 2) NOT NULL, 
	previous_adjustments NUMERIC(16, 2) NOT NULL, 
	net_payable_amount NUMERIC(16, 2) NOT NULL, 
	paid_amount NUMERIC(16, 2) NOT NULL, 
	status VARCHAR(30) NOT NULL, 
	remarks TEXT, 
	revision_history JSON NOT NULL, 
	prepared_by_id INTEGER NOT NULL, 
	approved_by_id INTEGER, 
	approved_at TIMESTAMP WITHOUT TIME ZONE, 
	version INTEGER NOT NULL, 
	idempotency_key VARCHAR(128), 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(contractor_id) REFERENCES contractors (id), 
	FOREIGN KEY(contract_id) REFERENCES contracts (id), 
	FOREIGN KEY(depot_id) REFERENCES depots (id), 
	FOREIGN KEY(prepared_by_id) REFERENCES users (id), 
	FOREIGN KEY(approved_by_id) REFERENCES users (id), 
	UNIQUE (idempotency_key)
);
CREATE INDEX ix_bills_bill_date ON bills (bill_date);
CREATE UNIQUE INDEX ix_bills_bill_number ON bills (bill_number);
CREATE INDEX ix_bills_contract_id ON bills (contract_id);
CREATE INDEX ix_bills_contractor_id ON bills (contractor_id);
CREATE INDEX ix_bills_depot_id ON bills (depot_id);
CREATE INDEX ix_bills_id ON bills (id);
CREATE INDEX ix_bills_status ON bills (status);

CREATE TABLE contract_rates (
	id SERIAL NOT NULL, 
	contract_id INTEGER NOT NULL, 
	activity_type_id INTEGER NOT NULL, 
	schedule_item_number VARCHAR(50) NOT NULL, 
	description TEXT NOT NULL, 
	unit_of_measurement VARCHAR(40) NOT NULL, 
	rate_mode VARCHAR(20) NOT NULL, 
	base_rate NUMERIC(14, 4) NOT NULL, 
	sor_percent_adjustment NUMERIC(8, 4) NOT NULL, 
	effective_rate NUMERIC(14, 4) NOT NULL, 
	effective_from DATE NOT NULL, 
	effective_to DATE, 
	is_billable BOOLEAN NOT NULL, 
	allow_with_composite BOOLEAN NOT NULL, 
	is_active BOOLEAN NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(contract_id) REFERENCES contracts (id) ON DELETE CASCADE, 
	FOREIGN KEY(activity_type_id) REFERENCES handling_activity_types (id)
);
CREATE INDEX ix_contract_rates_activity_type_id ON contract_rates (activity_type_id);
CREATE INDEX ix_contract_rates_contract_id ON contract_rates (contract_id);
CREATE INDEX ix_contract_rates_id ON contract_rates (id);

CREATE TABLE labourers (
	id SERIAL NOT NULL, 
	labour_code VARCHAR(40) NOT NULL, 
	full_name VARCHAR(150) NOT NULL, 
	contractor_id INTEGER NOT NULL, 
	mobile_number VARCHAR(20), 
	category VARCHAR(50) NOT NULL, 
	joining_date DATE, 
	current_gang_id INTEGER, 
	is_active BOOLEAN NOT NULL, 
	remarks TEXT, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(contractor_id) REFERENCES contractors (id), 
	FOREIGN KEY(current_gang_id) REFERENCES labour_gangs (id) ON DELETE SET NULL
);
CREATE INDEX ix_labourers_contractor_id ON labourers (contractor_id);
CREATE INDEX ix_labourers_id ON labourers (id);
CREATE UNIQUE INDEX ix_labourers_labour_code ON labourers (labour_code);

CREATE TABLE operations (
	id SERIAL NOT NULL, 
	operation_number VARCHAR(60) NOT NULL, 
	operation_kind VARCHAR(20) NOT NULL, 
	operation_subtype VARCHAR(50) NOT NULL, 
	operation_date DATE NOT NULL, 
	depot_id INTEGER NOT NULL, 
	railway_siding_id INTEGER, 
	contractor_id INTEGER NOT NULL, 
	contract_id INTEGER NOT NULL, 
	commodity_id INTEGER NOT NULL, 
	variety VARCHAR(80), 
	crop_year VARCHAR(20), 
	consignor VARCHAR(150), 
	consignee VARCHAR(150), 
	destination VARCHAR(150), 
	railway_receipt_number VARCHAR(80), 
	movement_order_number VARCHAR(80), 
	release_order_number VARCHAR(80), 
	planned_wagons INTEGER NOT NULL, 
	planned_trucks INTEGER NOT NULL, 
	expected_bags INTEGER NOT NULL, 
	expected_weight_mt NUMERIC(14, 4) NOT NULL, 
	actual_physical_bags INTEGER NOT NULL, 
	actual_physical_weight_mt NUMERIC(14, 4) NOT NULL, 
	status VARCHAR(30) NOT NULL, 
	is_locked BOOLEAN NOT NULL, 
	remarks TEXT, 
	created_by_id INTEGER NOT NULL, 
	verified_by_id INTEGER, 
	verified_at TIMESTAMP WITHOUT TIME ZONE, 
	version INTEGER NOT NULL, 
	idempotency_key VARCHAR(128), 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_op_expected_bags_nonneg CHECK (expected_bags >= 0), 
	CONSTRAINT ck_op_actual_bags_nonneg CHECK (actual_physical_bags >= 0), 
	FOREIGN KEY(depot_id) REFERENCES depots (id), 
	FOREIGN KEY(railway_siding_id) REFERENCES railway_sidings (id), 
	FOREIGN KEY(contractor_id) REFERENCES contractors (id), 
	FOREIGN KEY(contract_id) REFERENCES contracts (id), 
	FOREIGN KEY(commodity_id) REFERENCES commodities (id), 
	FOREIGN KEY(created_by_id) REFERENCES users (id), 
	FOREIGN KEY(verified_by_id) REFERENCES users (id), 
	UNIQUE (idempotency_key)
);
CREATE INDEX ix_operations_contract_id ON operations (contract_id);
CREATE INDEX ix_operations_contractor_id ON operations (contractor_id);
CREATE INDEX ix_operations_depot_id ON operations (depot_id);
CREATE INDEX ix_operations_id ON operations (id);
CREATE INDEX ix_operations_operation_date ON operations (operation_date);
CREATE INDEX ix_operations_operation_kind ON operations (operation_kind);
CREATE UNIQUE INDEX ix_operations_operation_number ON operations (operation_number);
CREATE INDEX ix_operations_status ON operations (status);

CREATE TABLE bill_items (
	id SERIAL NOT NULL, 
	bill_id INTEGER NOT NULL, 
	schedule_item_number VARCHAR(50), 
	activity_description TEXT NOT NULL, 
	unit_of_measurement VARCHAR(40) NOT NULL, 
	quantity NUMERIC(14, 4) NOT NULL, 
	distance_km NUMERIC(10, 3), 
	rate NUMERIC(14, 4) NOT NULL, 
	amount NUMERIC(16, 2) NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(bill_id) REFERENCES bills (id) ON DELETE CASCADE
);
CREATE INDEX ix_bill_items_bill_id ON bill_items (bill_id);
CREATE INDEX ix_bill_items_id ON bill_items (id);

CREATE TABLE contract_rate_revisions (
	id SERIAL NOT NULL, 
	contract_rate_id INTEGER NOT NULL, 
	previous_rate NUMERIC(14, 4) NOT NULL, 
	new_rate NUMERIC(14, 4) NOT NULL, 
	effective_from DATE NOT NULL, 
	reason TEXT NOT NULL, 
	revised_by_id INTEGER NOT NULL, 
	revised_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(contract_rate_id) REFERENCES contract_rates (id) ON DELETE CASCADE, 
	FOREIGN KEY(revised_by_id) REFERENCES users (id)
);
CREATE INDEX ix_contract_rate_revisions_contract_rate_id ON contract_rate_revisions (contract_rate_id);
CREATE INDEX ix_contract_rate_revisions_id ON contract_rate_revisions (id);

CREATE TABLE gang_members (
	id SERIAL NOT NULL, 
	gang_id INTEGER NOT NULL, 
	labourer_id INTEGER NOT NULL, 
	effective_from TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	effective_to TIMESTAMP WITHOUT TIME ZONE, 
	is_temporary_transfer BOOLEAN NOT NULL, 
	remarks TEXT, 
	PRIMARY KEY (id), 
	FOREIGN KEY(gang_id) REFERENCES labour_gangs (id) ON DELETE CASCADE, 
	FOREIGN KEY(labourer_id) REFERENCES labourers (id) ON DELETE CASCADE
);
CREATE INDEX ix_gang_members_gang_id ON gang_members (gang_id);
CREATE INDEX ix_gang_members_id ON gang_members (id);
CREATE INDEX ix_gang_members_labourer_id ON gang_members (labourer_id);

CREATE TABLE labour_attendance (
	id SERIAL NOT NULL, 
	attendance_date DATE NOT NULL, 
	shift VARCHAR(20) NOT NULL, 
	labourer_id INTEGER NOT NULL, 
	gang_id INTEGER, 
	status VARCHAR(20) NOT NULL, 
	in_time TIMESTAMP WITHOUT TIME ZONE, 
	out_time TIMESTAMP WITHOUT TIME ZONE, 
	overtime_hours NUMERIC(6, 2) NOT NULL, 
	remarks TEXT, 
	marked_by_id INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_attendance_day_shift_labour UNIQUE (attendance_date, shift, labourer_id), 
	FOREIGN KEY(labourer_id) REFERENCES labourers (id) ON DELETE CASCADE, 
	FOREIGN KEY(gang_id) REFERENCES labour_gangs (id) ON DELETE SET NULL, 
	FOREIGN KEY(marked_by_id) REFERENCES users (id)
);
CREATE INDEX ix_labour_attendance_attendance_date ON labour_attendance (attendance_date);
CREATE INDEX ix_labour_attendance_id ON labour_attendance (id);
CREATE INDEX ix_labour_attendance_labourer_id ON labour_attendance (labourer_id);

CREATE TABLE operation_approvals (
	id SERIAL NOT NULL, 
	operation_id INTEGER NOT NULL, 
	action VARCHAR(30) NOT NULL, 
	acted_by_id INTEGER NOT NULL, 
	remarks TEXT, 
	acted_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(operation_id) REFERENCES operations (id) ON DELETE CASCADE, 
	FOREIGN KEY(acted_by_id) REFERENCES users (id)
);
CREATE INDEX ix_operation_approvals_id ON operation_approvals (id);
CREATE INDEX ix_operation_approvals_operation_id ON operation_approvals (operation_id);

CREATE TABLE payments (
	id SERIAL NOT NULL, 
	bill_id INTEGER NOT NULL, 
	payment_date DATE NOT NULL, 
	amount NUMERIC(16, 2) NOT NULL, 
	payment_reference VARCHAR(120) NOT NULL, 
	payment_mode VARCHAR(40) NOT NULL, 
	remarks TEXT, 
	recorded_by_id INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(bill_id) REFERENCES bills (id) ON DELETE CASCADE, 
	FOREIGN KEY(recorded_by_id) REFERENCES users (id)
);
CREATE INDEX ix_payments_bill_id ON payments (bill_id);
CREATE INDEX ix_payments_id ON payments (id);

CREATE TABLE railway_rakes (
	id SERIAL NOT NULL, 
	operation_id INTEGER NOT NULL, 
	rake_number VARCHAR(80) NOT NULL, 
	railway_station VARCHAR(150), 
	railway_receipt_number VARCHAR(80), 
	placement_datetime TIMESTAMP WITHOUT TIME ZONE, 
	release_datetime TIMESTAMP WITHOUT TIME ZONE, 
	total_wagons INTEGER NOT NULL, 
	status VARCHAR(30) NOT NULL, 
	remarks TEXT, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(operation_id) REFERENCES operations (id) ON DELETE CASCADE
);
CREATE INDEX ix_railway_rakes_id ON railway_rakes (id);
CREATE INDEX ix_railway_rakes_operation_id ON railway_rakes (operation_id);
CREATE INDEX ix_railway_rakes_rake_number ON railway_rakes (rake_number);

CREATE TABLE workslips (
	id SERIAL NOT NULL, 
	workslip_number VARCHAR(60) NOT NULL, 
	workslip_date DATE NOT NULL, 
	contractor_id INTEGER NOT NULL, 
	contract_id INTEGER NOT NULL, 
	depot_id INTEGER NOT NULL, 
	railway_siding_id INTEGER, 
	operation_id INTEGER, 
	operation_kind VARCHAR(20) NOT NULL, 
	rake_number VARCHAR(80), 
	railway_receipt_number VARCHAR(80), 
	commodity_id INTEGER, 
	period_from DATE, 
	period_to DATE, 
	total_bags INTEGER NOT NULL, 
	total_weight_mt NUMERIC(14, 4) NOT NULL, 
	total_amount NUMERIC(16, 2) NOT NULL, 
	status VARCHAR(30) NOT NULL, 
	is_locked BOOLEAN NOT NULL, 
	remarks TEXT, 
	revision_notes TEXT, 
	prepared_by_id INTEGER NOT NULL, 
	verified_by_id INTEGER, 
	approved_by_id INTEGER, 
	approved_at TIMESTAMP WITHOUT TIME ZONE, 
	version INTEGER NOT NULL, 
	idempotency_key VARCHAR(128), 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(contractor_id) REFERENCES contractors (id), 
	FOREIGN KEY(contract_id) REFERENCES contracts (id), 
	FOREIGN KEY(depot_id) REFERENCES depots (id), 
	FOREIGN KEY(railway_siding_id) REFERENCES railway_sidings (id), 
	FOREIGN KEY(operation_id) REFERENCES operations (id), 
	FOREIGN KEY(commodity_id) REFERENCES commodities (id), 
	FOREIGN KEY(prepared_by_id) REFERENCES users (id), 
	FOREIGN KEY(verified_by_id) REFERENCES users (id), 
	FOREIGN KEY(approved_by_id) REFERENCES users (id), 
	UNIQUE (idempotency_key)
);
CREATE INDEX ix_workslips_contract_id ON workslips (contract_id);
CREATE INDEX ix_workslips_contractor_id ON workslips (contractor_id);
CREATE INDEX ix_workslips_depot_id ON workslips (depot_id);
CREATE INDEX ix_workslips_id ON workslips (id);
CREATE INDEX ix_workslips_operation_id ON workslips (operation_id);
CREATE INDEX ix_workslips_status ON workslips (status);
CREATE INDEX ix_workslips_workslip_date ON workslips (workslip_date);
CREATE UNIQUE INDEX ix_workslips_workslip_number ON workslips (workslip_number);

CREATE TABLE bill_workslip_links (
	id SERIAL NOT NULL, 
	bill_id INTEGER NOT NULL, 
	workslip_id INTEGER NOT NULL, 
	is_active BOOLEAN NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(bill_id) REFERENCES bills (id) ON DELETE CASCADE, 
	FOREIGN KEY(workslip_id) REFERENCES workslips (id)
);
CREATE INDEX ix_bill_workslip_links_bill_id ON bill_workslip_links (bill_id);
CREATE INDEX ix_bill_workslip_links_id ON bill_workslip_links (id);
CREATE INDEX ix_bill_workslip_links_workslip_id ON bill_workslip_links (workslip_id);
CREATE INDEX ix_bwl_ws_active ON bill_workslip_links (workslip_id, is_active);

CREATE TABLE railway_wagons (
	id SERIAL NOT NULL, 
	operation_id INTEGER NOT NULL, 
	rake_id INTEGER, 
	wagon_number VARCHAR(40) NOT NULL, 
	wagon_type VARCHAR(40), 
	commodity_id INTEGER NOT NULL, 
	expected_bags INTEGER NOT NULL, 
	expected_weight_mt NUMERIC(14, 4) NOT NULL, 
	actual_bags INTEGER NOT NULL, 
	actual_weight_mt NUMERIC(14, 4) NOT NULL, 
	damaged_bags INTEGER NOT NULL, 
	shortage_bags INTEGER NOT NULL, 
	excess_bags INTEGER NOT NULL, 
	balance_bags INTEGER NOT NULL, 
	start_time TIMESTAMP WITHOUT TIME ZONE, 
	completion_time TIMESTAMP WITHOUT TIME ZONE, 
	status VARCHAR(40) NOT NULL, 
	remarks TEXT, 
	version INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_operation_wagon_number UNIQUE (operation_id, wagon_number), 
	CONSTRAINT ck_wagon_expected_nonneg CHECK (expected_bags >= 0), 
	CONSTRAINT ck_wagon_actual_nonneg CHECK (actual_bags >= 0), 
	CONSTRAINT ck_wagon_damaged_nonneg CHECK (damaged_bags >= 0), 
	FOREIGN KEY(operation_id) REFERENCES operations (id) ON DELETE CASCADE, 
	FOREIGN KEY(rake_id) REFERENCES railway_rakes (id) ON DELETE SET NULL, 
	FOREIGN KEY(commodity_id) REFERENCES commodities (id)
);
CREATE INDEX ix_railway_wagons_id ON railway_wagons (id);
CREATE INDEX ix_railway_wagons_operation_id ON railway_wagons (operation_id);
CREATE INDEX ix_railway_wagons_rake_id ON railway_wagons (rake_id);
CREATE INDEX ix_railway_wagons_status ON railway_wagons (status);
CREATE INDEX ix_railway_wagons_wagon_number ON railway_wagons (wagon_number);

CREATE TABLE workslip_items (
	id SERIAL NOT NULL, 
	workslip_id INTEGER NOT NULL, 
	activity_type_id INTEGER NOT NULL, 
	contract_rate_id INTEGER, 
	schedule_item_number VARCHAR(50), 
	description TEXT NOT NULL, 
	unit_of_measurement VARCHAR(40) NOT NULL, 
	quantity NUMERIC(14, 4) NOT NULL, 
	bags_count INTEGER NOT NULL, 
	weight_mt NUMERIC(14, 4) NOT NULL, 
	distance_km NUMERIC(10, 3), 
	applicable_rate NUMERIC(14, 4) NOT NULL, 
	calculated_amount NUMERIC(16, 2) NOT NULL, 
	wagon_summary TEXT, 
	truck_summary TEXT, 
	PRIMARY KEY (id), 
	FOREIGN KEY(workslip_id) REFERENCES workslips (id) ON DELETE CASCADE, 
	FOREIGN KEY(activity_type_id) REFERENCES handling_activity_types (id), 
	FOREIGN KEY(contract_rate_id) REFERENCES contract_rates (id)
);
CREATE INDEX ix_workslip_items_id ON workslip_items (id);
CREATE INDEX ix_workslip_items_workslip_id ON workslip_items (workslip_id);

CREATE TABLE truck_trips (
	id SERIAL NOT NULL, 
	trip_number VARCHAR(60) NOT NULL, 
	trip_date DATE NOT NULL, 
	truck_id INTEGER NOT NULL, 
	operation_id INTEGER NOT NULL, 
	wagon_id INTEGER, 
	godown_id INTEGER, 
	commodity_id INTEGER NOT NULL, 
	source_location VARCHAR(150) NOT NULL, 
	destination_location VARCHAR(150) NOT NULL, 
	bags_loaded INTEGER NOT NULL, 
	bags_unloaded INTEGER NOT NULL, 
	balance_bags INTEGER NOT NULL, 
	gross_weight_mt NUMERIC(14, 4), 
	tare_weight_mt NUMERIC(14, 4), 
	net_weight_mt NUMERIC(14, 4), 
	loading_gang_id INTEGER, 
	unloading_gang_id INTEGER, 
	arrival_time TIMESTAMP WITHOUT TIME ZONE, 
	loading_start_time TIMESTAMP WITHOUT TIME ZONE, 
	loading_completion_time TIMESTAMP WITHOUT TIME ZONE, 
	departure_time TIMESTAMP WITHOUT TIME ZONE, 
	destination_arrival_time TIMESTAMP WITHOUT TIME ZONE, 
	unloading_completion_time TIMESTAMP WITHOUT TIME ZONE, 
	trip_distance_km NUMERIC(10, 3), 
	status VARCHAR(30) NOT NULL, 
	discrepancy_notes TEXT, 
	remarks TEXT, 
	created_by_id INTEGER NOT NULL, 
	idempotency_key VARCHAR(128), 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_trip_loaded_nonneg CHECK (bags_loaded >= 0), 
	CONSTRAINT ck_trip_unloaded_nonneg CHECK (bags_unloaded >= 0), 
	FOREIGN KEY(truck_id) REFERENCES trucks (id), 
	FOREIGN KEY(operation_id) REFERENCES operations (id) ON DELETE CASCADE, 
	FOREIGN KEY(wagon_id) REFERENCES railway_wagons (id) ON DELETE SET NULL, 
	FOREIGN KEY(godown_id) REFERENCES godowns (id) ON DELETE SET NULL, 
	FOREIGN KEY(commodity_id) REFERENCES commodities (id), 
	FOREIGN KEY(loading_gang_id) REFERENCES labour_gangs (id) ON DELETE SET NULL, 
	FOREIGN KEY(unloading_gang_id) REFERENCES labour_gangs (id) ON DELETE SET NULL, 
	FOREIGN KEY(created_by_id) REFERENCES users (id), 
	UNIQUE (idempotency_key)
);
CREATE INDEX ix_truck_trips_id ON truck_trips (id);
CREATE INDEX ix_truck_trips_operation_id ON truck_trips (operation_id);
CREATE INDEX ix_truck_trips_status ON truck_trips (status);
CREATE INDEX ix_truck_trips_trip_date ON truck_trips (trip_date);
CREATE UNIQUE INDEX ix_truck_trips_trip_number ON truck_trips (trip_number);
CREATE INDEX ix_truck_trips_truck_id ON truck_trips (truck_id);
CREATE INDEX ix_truck_trips_wagon_id ON truck_trips (wagon_id);

CREATE TABLE gang_assignments (
	id SERIAL NOT NULL, 
	operation_id INTEGER NOT NULL, 
	gang_id INTEGER NOT NULL, 
	subgroup_label VARCHAR(40), 
	wagon_id INTEGER, 
	truck_id INTEGER, 
	truck_trip_id INTEGER, 
	godown_id INTEGER, 
	activity_type_id INTEGER NOT NULL, 
	labour_count INTEGER NOT NULL, 
	planned_bags INTEGER NOT NULL, 
	actual_bags INTEGER NOT NULL, 
	start_time TIMESTAMP WITHOUT TIME ZONE, 
	completion_time TIMESTAMP WITHOUT TIME ZONE, 
	status VARCHAR(30) NOT NULL, 
	remarks TEXT, 
	assigned_by_id INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(operation_id) REFERENCES operations (id) ON DELETE CASCADE, 
	FOREIGN KEY(gang_id) REFERENCES labour_gangs (id), 
	FOREIGN KEY(wagon_id) REFERENCES railway_wagons (id) ON DELETE SET NULL, 
	FOREIGN KEY(truck_id) REFERENCES trucks (id) ON DELETE SET NULL, 
	FOREIGN KEY(truck_trip_id) REFERENCES truck_trips (id) ON DELETE SET NULL, 
	FOREIGN KEY(godown_id) REFERENCES godowns (id) ON DELETE SET NULL, 
	FOREIGN KEY(activity_type_id) REFERENCES handling_activity_types (id), 
	FOREIGN KEY(assigned_by_id) REFERENCES users (id)
);
CREATE INDEX ix_gang_assignments_gang_id ON gang_assignments (gang_id);
CREATE INDEX ix_gang_assignments_id ON gang_assignments (id);
CREATE INDEX ix_gang_assignments_operation_id ON gang_assignments (operation_id);
CREATE INDEX ix_gang_assignments_truck_id ON gang_assignments (truck_id);
CREATE INDEX ix_gang_assignments_wagon_id ON gang_assignments (wagon_id);

CREATE TABLE handling_transactions (
	id SERIAL NOT NULL, 
	transaction_code VARCHAR(60) NOT NULL, 
	operation_id INTEGER NOT NULL, 
	operation_kind VARCHAR(20) NOT NULL, 
	transaction_date DATE NOT NULL, 
	shift VARCHAR(20) NOT NULL, 
	contractor_id INTEGER NOT NULL, 
	depot_id INTEGER NOT NULL, 
	railway_siding_id INTEGER, 
	commodity_id INTEGER NOT NULL, 
	source_location VARCHAR(150) NOT NULL, 
	destination_location VARCHAR(150) NOT NULL, 
	wagon_id INTEGER, 
	truck_id INTEGER, 
	truck_trip_id INTEGER, 
	godown_id INTEGER, 
	stack_number VARCHAR(40), 
	gang_id INTEGER, 
	labour_count INTEGER NOT NULL, 
	activity_type_id INTEGER NOT NULL, 
	planned_bags INTEGER NOT NULL, 
	actual_bags INTEGER NOT NULL, 
	weight_mt NUMERIC(14, 4) NOT NULL, 
	distance_km NUMERIC(10, 3), 
	start_time TIMESTAMP WITHOUT TIME ZONE, 
	end_time TIMESTAMP WITHOUT TIME ZONE, 
	is_physical_stock_event BOOLEAN NOT NULL, 
	remarks TEXT, 
	entered_by_id INTEGER NOT NULL, 
	verified_by_id INTEGER, 
	verified_at TIMESTAMP WITHOUT TIME ZONE, 
	approval_status VARCHAR(30) NOT NULL, 
	is_locked BOOLEAN NOT NULL, 
	return_reason TEXT, 
	version INTEGER NOT NULL, 
	idempotency_key VARCHAR(128), 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_ht_planned_bags_nonneg CHECK (planned_bags >= 0), 
	CONSTRAINT ck_ht_actual_bags_nonneg CHECK (actual_bags >= 0), 
	CONSTRAINT ck_ht_labour_count_nonneg CHECK (labour_count >= 0), 
	FOREIGN KEY(operation_id) REFERENCES operations (id) ON DELETE CASCADE, 
	FOREIGN KEY(contractor_id) REFERENCES contractors (id), 
	FOREIGN KEY(depot_id) REFERENCES depots (id), 
	FOREIGN KEY(railway_siding_id) REFERENCES railway_sidings (id), 
	FOREIGN KEY(commodity_id) REFERENCES commodities (id), 
	FOREIGN KEY(wagon_id) REFERENCES railway_wagons (id) ON DELETE SET NULL, 
	FOREIGN KEY(truck_id) REFERENCES trucks (id) ON DELETE SET NULL, 
	FOREIGN KEY(truck_trip_id) REFERENCES truck_trips (id) ON DELETE SET NULL, 
	FOREIGN KEY(godown_id) REFERENCES godowns (id) ON DELETE SET NULL, 
	FOREIGN KEY(gang_id) REFERENCES labour_gangs (id) ON DELETE SET NULL, 
	FOREIGN KEY(activity_type_id) REFERENCES handling_activity_types (id), 
	FOREIGN KEY(entered_by_id) REFERENCES users (id), 
	FOREIGN KEY(verified_by_id) REFERENCES users (id), 
	UNIQUE (idempotency_key)
);
CREATE INDEX ix_handling_transactions_activity_type_id ON handling_transactions (activity_type_id);
CREATE INDEX ix_handling_transactions_approval_status ON handling_transactions (approval_status);
CREATE INDEX ix_handling_transactions_contractor_id ON handling_transactions (contractor_id);
CREATE INDEX ix_handling_transactions_depot_id ON handling_transactions (depot_id);
CREATE INDEX ix_handling_transactions_gang_id ON handling_transactions (gang_id);
CREATE INDEX ix_handling_transactions_id ON handling_transactions (id);
CREATE INDEX ix_handling_transactions_operation_id ON handling_transactions (operation_id);
CREATE INDEX ix_handling_transactions_operation_kind ON handling_transactions (operation_kind);
CREATE UNIQUE INDEX ix_handling_transactions_transaction_code ON handling_transactions (transaction_code);
CREATE INDEX ix_handling_transactions_transaction_date ON handling_transactions (transaction_date);
CREATE INDEX ix_handling_transactions_truck_id ON handling_transactions (truck_id);
CREATE INDEX ix_handling_transactions_wagon_id ON handling_transactions (wagon_id);
CREATE INDEX ix_ht_op_activity ON handling_transactions (operation_id, activity_type_id);

CREATE TABLE physical_movements (
	id SERIAL NOT NULL, 
	operation_id INTEGER NOT NULL, 
	movement_kind VARCHAR(20) NOT NULL, 
	movement_date DATE NOT NULL, 
	commodity_id INTEGER NOT NULL, 
	wagon_id INTEGER, 
	truck_trip_id INTEGER, 
	godown_id INTEGER, 
	stack_number VARCHAR(40), 
	physical_bags INTEGER NOT NULL, 
	physical_weight_mt NUMERIC(14, 4) NOT NULL, 
	damaged_bags INTEGER NOT NULL, 
	shortage_bags INTEGER NOT NULL, 
	excess_bags INTEGER NOT NULL, 
	remarks TEXT, 
	recorded_by_id INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_phys_bags_nonneg CHECK (physical_bags >= 0), 
	FOREIGN KEY(operation_id) REFERENCES operations (id) ON DELETE CASCADE, 
	FOREIGN KEY(commodity_id) REFERENCES commodities (id), 
	FOREIGN KEY(wagon_id) REFERENCES railway_wagons (id) ON DELETE SET NULL, 
	FOREIGN KEY(truck_trip_id) REFERENCES truck_trips (id) ON DELETE SET NULL, 
	FOREIGN KEY(godown_id) REFERENCES godowns (id) ON DELETE SET NULL, 
	FOREIGN KEY(recorded_by_id) REFERENCES users (id)
);
CREATE INDEX ix_physical_movements_id ON physical_movements (id);
CREATE INDEX ix_physical_movements_movement_date ON physical_movements (movement_date);
CREATE INDEX ix_physical_movements_operation_id ON physical_movements (operation_id);
CREATE INDEX ix_physical_movements_truck_trip_id ON physical_movements (truck_trip_id);
CREATE INDEX ix_physical_movements_wagon_id ON physical_movements (wagon_id);

CREATE TABLE handling_transaction_revisions (
	id SERIAL NOT NULL, 
	transaction_id INTEGER NOT NULL, 
	revision_number INTEGER NOT NULL, 
	previous_snapshot JSON NOT NULL, 
	updated_snapshot JSON NOT NULL, 
	reason TEXT NOT NULL, 
	authorized_by_id INTEGER NOT NULL, 
	authorized_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(transaction_id) REFERENCES handling_transactions (id) ON DELETE CASCADE, 
	FOREIGN KEY(authorized_by_id) REFERENCES users (id)
);
CREATE INDEX ix_handling_transaction_revisions_id ON handling_transaction_revisions (id);
CREATE INDEX ix_handling_transaction_revisions_transaction_id ON handling_transaction_revisions (transaction_id);

CREATE TABLE workslip_transaction_links (
	id SERIAL NOT NULL, 
	workslip_id INTEGER NOT NULL, 
	workslip_item_id INTEGER NOT NULL, 
	handling_transaction_id INTEGER NOT NULL, 
	original_bags INTEGER NOT NULL, 
	included_bags INTEGER NOT NULL, 
	included_weight_mt NUMERIC(14, 4) NOT NULL, 
	is_active BOOLEAN NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(workslip_id) REFERENCES workslips (id) ON DELETE CASCADE, 
	FOREIGN KEY(workslip_item_id) REFERENCES workslip_items (id) ON DELETE CASCADE, 
	FOREIGN KEY(handling_transaction_id) REFERENCES handling_transactions (id)
);
CREATE INDEX ix_workslip_transaction_links_handling_transaction_id ON workslip_transaction_links (handling_transaction_id);
CREATE INDEX ix_workslip_transaction_links_id ON workslip_transaction_links (id);
CREATE INDEX ix_workslip_transaction_links_workslip_id ON workslip_transaction_links (workslip_id);
CREATE INDEX ix_workslip_transaction_links_workslip_item_id ON workslip_transaction_links (workslip_item_id);
CREATE INDEX ix_wtl_txn_active ON workslip_transaction_links (handling_transaction_id, is_active);

COMMIT;