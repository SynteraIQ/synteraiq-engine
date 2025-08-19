--
-- PostgreSQL database dump
--

-- Dumped from database version 15.13
-- Dumped by pg_dump version 15.13

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Name: pg_trgm; Type: EXTENSION; Schema: -; Owner: -
--

CREATE EXTENSION IF NOT EXISTS pg_trgm WITH SCHEMA public;


--
-- Name: EXTENSION pg_trgm; Type: COMMENT; Schema: -; Owner: 
--

COMMENT ON EXTENSION pg_trgm IS 'text similarity measurement and index searching based on trigrams';


--
-- Name: pgcrypto; Type: EXTENSION; Schema: -; Owner: -
--

CREATE EXTENSION IF NOT EXISTS pgcrypto WITH SCHEMA public;


--
-- Name: EXTENSION pgcrypto; Type: COMMENT; Schema: -; Owner: 
--

COMMENT ON EXTENSION pgcrypto IS 'cryptographic functions';


SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: accounts; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.accounts (
    id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    created_by uuid,
    updated_by uuid,
    deleted_at timestamp with time zone,
    deleted_by uuid,
    name character varying(255) NOT NULL,
    slug character varying(100) NOT NULL,
    display_name character varying(255) NOT NULL,
    description character varying(500),
    type character varying(50) DEFAULT 'BUSINESS'::character varying NOT NULL,
    tax_id character varying(50),
    industry character varying(50),
    company_size character varying(20),
    regulatory_region character varying(50),
    primary_email character varying(255),
    primary_phone character varying(50),
    status character varying(50) DEFAULT 'ACTIVE'::character varying NOT NULL,
    country character varying(3) DEFAULT 'IND'::character varying NOT NULL,
    currency character varying(10) DEFAULT 'INR'::character varying NOT NULL,
    timezone character varying(50) DEFAULT 'Asia/Kolkata'::character varying NOT NULL,
    language character varying(10) DEFAULT 'en-IN'::character varying NOT NULL,
    subscription_tier character varying(50) DEFAULT 'trial'::character varying NOT NULL,
    max_workspaces integer DEFAULT 10 NOT NULL,
    max_users integer DEFAULT 50 NOT NULL,
    ui_labels jsonb DEFAULT '{}'::jsonb NOT NULL,
    settings jsonb DEFAULT '{}'::jsonb NOT NULL,
    metadata jsonb DEFAULT '{}'::jsonb NOT NULL
);


ALTER TABLE public.accounts OWNER TO postgres;

--
-- Name: alembic_version; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.alembic_version (
    version_num character varying(32) NOT NULL
);


ALTER TABLE public.alembic_version OWNER TO postgres;

--
-- Name: aop_project_years; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.aop_project_years (
    id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    created_by uuid,
    updated_by uuid,
    account_id uuid NOT NULL,
    deleted_at timestamp with time zone,
    deleted_by uuid,
    project_id uuid NOT NULL,
    fiscal_year integer NOT NULL,
    currency character varying(3) DEFAULT 'USD'::character varying NOT NULL,
    exchange_rate numeric(10,6) DEFAULT 1.0 NOT NULL,
    amount_in_currency numeric(15,2),
    amount_in_base numeric(15,2),
    planned numeric(15,2) DEFAULT '0'::numeric NOT NULL,
    actuals_till_date numeric(15,2) DEFAULT '0'::numeric NOT NULL,
    estimate numeric(15,2) DEFAULT '0'::numeric NOT NULL,
    likely numeric(15,2) DEFAULT '0'::numeric NOT NULL,
    approved numeric(15,2) DEFAULT '0'::numeric NOT NULL
);


ALTER TABLE public.aop_project_years OWNER TO postgres;

--
-- Name: aop_projects; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.aop_projects (
    id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    created_by uuid,
    updated_by uuid,
    account_id uuid NOT NULL,
    workspace_id uuid NOT NULL,
    deleted_at timestamp with time zone,
    deleted_by uuid,
    version character varying(20) DEFAULT '1.0.0'::character varying NOT NULL,
    is_current boolean DEFAULT false NOT NULL,
    published_at timestamp with time zone,
    published_by uuid,
    archived_at timestamp with time zone,
    archived_by uuid,
    archived_reason text,
    version_metadata jsonb DEFAULT '{}'::jsonb NOT NULL,
    version_status character varying(20) DEFAULT 'draft'::character varying NOT NULL,
    parent_version_id uuid,
    department character varying(100) NOT NULL,
    project_no character varying(50) NOT NULL,
    name character varying(255) NOT NULL,
    description text,
    type character varying(100) DEFAULT ''::character varying NOT NULL,
    nature character varying(100) DEFAULT ''::character varying NOT NULL,
    priority character varying(50) DEFAULT 'MEDIUM'::character varying NOT NULL,
    category character varying(100),
    io_wbs_issued boolean DEFAULT false NOT NULL,
    wbs_number character varying(100),
    covered_in_mytp boolean DEFAULT false NOT NULL,
    status character varying(100) DEFAULT 'draft'::character varying NOT NULL,
    department_id uuid
);


ALTER TABLE public.aop_projects OWNER TO postgres;

--
-- Name: COLUMN aop_projects.department_id; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.aop_projects.department_id IS 'Link to Department entity';


--
-- Name: aop_upload_history; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.aop_upload_history (
    id uuid NOT NULL,
    created_at timestamp without time zone NOT NULL,
    updated_at timestamp without time zone NOT NULL,
    created_by uuid,
    updated_by uuid,
    account_id uuid NOT NULL,
    deleted_at timestamp without time zone,
    deleted_by uuid,
    filename character varying(255) NOT NULL,
    file_size integer,
    file_type character varying(50),
    version integer NOT NULL,
    version_note text,
    status character varying(50) NOT NULL,
    projects_created integer DEFAULT 0 NOT NULL,
    projects_updated integer DEFAULT 0 NOT NULL,
    projects_skipped integer DEFAULT 0 NOT NULL,
    total_rows integer NOT NULL,
    error_count integer DEFAULT 0 NOT NULL,
    errors jsonb,
    warnings jsonb,
    processing_time_ms integer,
    uploaded_by uuid NOT NULL,
    metadata_json jsonb
);


ALTER TABLE public.aop_upload_history OWNER TO postgres;

--
-- Name: approval_thresholds; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.approval_thresholds (
    id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    created_by uuid,
    updated_by uuid,
    account_id uuid NOT NULL,
    workspace_id uuid NOT NULL,
    deleted_at timestamp with time zone,
    deleted_by uuid,
    min_amount numeric(15,2) NOT NULL,
    max_amount numeric(15,2),
    approval_role character varying(50) NOT NULL,
    approval_level integer NOT NULL,
    approval_title character varying(100) NOT NULL,
    sla_hours integer DEFAULT 48 NOT NULL,
    can_delegate boolean DEFAULT true NOT NULL,
    auto_approve_below numeric(15,2),
    skip_if_budgeted boolean DEFAULT false NOT NULL,
    is_active boolean DEFAULT true NOT NULL,
    notification_template character varying(50),
    CONSTRAINT check_approval_level CHECK (((approval_level > 0) AND (approval_level <= 10))),
    CONSTRAINT check_positive_amounts CHECK ((min_amount >= (0)::numeric)),
    CONSTRAINT check_valid_range CHECK ((min_amount <= max_amount))
);


ALTER TABLE public.approval_thresholds OWNER TO postgres;

--
-- Name: capex_attachments; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.capex_attachments (
    proposal_id uuid NOT NULL,
    file_name character varying(255) NOT NULL,
    file_extension character varying(10) NOT NULL,
    mime_type character varying(100) NOT NULL,
    file_size integer NOT NULL,
    storage_path character varying(500),
    storage_bucket character varying(100),
    checksum character varying(64),
    attachment_type character varying(50) NOT NULL,
    description text,
    status character varying(20) NOT NULL,
    is_public boolean NOT NULL,
    virus_scanned boolean NOT NULL,
    virus_scan_result character varying(50),
    uploaded_by uuid,
    uploaded_at timestamp without time zone NOT NULL,
    download_count integer NOT NULL,
    last_accessed_at timestamp without time zone,
    expires_at timestamp without time zone,
    id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    created_by uuid,
    updated_by uuid,
    account_id uuid NOT NULL,
    deleted_at timestamp with time zone,
    deleted_by uuid
);


ALTER TABLE public.capex_attachments OWNER TO postgres;

--
-- Name: COLUMN capex_attachments.proposal_id; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.capex_attachments.proposal_id IS 'Parent proposal ID';


--
-- Name: COLUMN capex_attachments.file_name; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.capex_attachments.file_name IS 'Original file name';


--
-- Name: COLUMN capex_attachments.file_extension; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.capex_attachments.file_extension IS 'File extension (pdf, xlsx, etc.)';


--
-- Name: COLUMN capex_attachments.mime_type; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.capex_attachments.mime_type IS 'MIME type of the file';


--
-- Name: COLUMN capex_attachments.file_size; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.capex_attachments.file_size IS 'File size in bytes';


--
-- Name: COLUMN capex_attachments.storage_path; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.capex_attachments.storage_path IS 'Path/key in storage backend';


--
-- Name: COLUMN capex_attachments.storage_bucket; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.capex_attachments.storage_bucket IS 'Storage bucket/container name';


--
-- Name: COLUMN capex_attachments.checksum; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.capex_attachments.checksum IS 'File checksum for integrity';


--
-- Name: COLUMN capex_attachments.attachment_type; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.capex_attachments.attachment_type IS 'Type of attachment';


--
-- Name: COLUMN capex_attachments.description; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.capex_attachments.description IS 'Description of the attachment';


--
-- Name: COLUMN capex_attachments.status; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.capex_attachments.status IS 'Current status of attachment';


--
-- Name: COLUMN capex_attachments.is_public; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.capex_attachments.is_public IS 'Whether attachment is publicly accessible';


--
-- Name: COLUMN capex_attachments.virus_scanned; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.capex_attachments.virus_scanned IS 'Whether file has been virus scanned';


--
-- Name: COLUMN capex_attachments.virus_scan_result; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.capex_attachments.virus_scan_result IS 'Result of virus scan';


--
-- Name: COLUMN capex_attachments.uploaded_by; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.capex_attachments.uploaded_by IS 'User who uploaded the file';


--
-- Name: COLUMN capex_attachments.uploaded_at; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.capex_attachments.uploaded_at IS 'Upload timestamp';


--
-- Name: COLUMN capex_attachments.download_count; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.capex_attachments.download_count IS 'Number of times downloaded';


--
-- Name: COLUMN capex_attachments.last_accessed_at; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.capex_attachments.last_accessed_at IS 'Last access timestamp';


--
-- Name: COLUMN capex_attachments.expires_at; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.capex_attachments.expires_at IS 'Expiration time for temporary files';


--
-- Name: COLUMN capex_attachments.created_by; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.capex_attachments.created_by IS 'User ID who created this record (no FK constraint)';


--
-- Name: COLUMN capex_attachments.updated_by; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.capex_attachments.updated_by IS 'User ID who updated this record (no FK constraint)';


--
-- Name: COLUMN capex_attachments.deleted_by; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.capex_attachments.deleted_by IS 'User ID who deleted this record (no FK constraint)';


--
-- Name: capex_proposals; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.capex_proposals (
    id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    created_by uuid,
    updated_by uuid,
    account_id uuid NOT NULL,
    workspace_id uuid NOT NULL,
    deleted_at timestamp with time zone,
    deleted_by uuid,
    version character varying(20) DEFAULT '1.0.0'::character varying NOT NULL,
    is_current boolean DEFAULT false NOT NULL,
    published_at timestamp with time zone,
    published_by uuid,
    archived_at timestamp with time zone,
    archived_by uuid,
    archived_reason text,
    version_metadata jsonb DEFAULT '{}'::jsonb NOT NULL,
    version_status character varying(20) DEFAULT 'draft'::character varying NOT NULL,
    parent_version_id uuid,
    proposal_no character varying(50) NOT NULL,
    name character varying(255) NOT NULL,
    description text,
    category character varying(50) NOT NULL,
    aop_project_id uuid,
    currency character varying(3) DEFAULT 'USD'::character varying NOT NULL,
    budget_requested numeric(15,2) NOT NULL,
    exchange_rate numeric(10,6) DEFAULT 1.0 NOT NULL,
    budget_base numeric(15,2) NOT NULL,
    cost_breakdown jsonb DEFAULT '{}'::jsonb NOT NULL,
    justification text,
    payback_roi text,
    priority character varying(20) DEFAULT 'MEDIUM'::character varying NOT NULL,
    expected_completion_date date,
    vendor_details jsonb DEFAULT '{}'::jsonb NOT NULL,
    status character varying(50) DEFAULT 'draft'::character varying NOT NULL,
    submitted_by uuid,
    submitted_at timestamp with time zone,
    approved_by uuid,
    approved_at timestamp with time zone,
    approval_notes text,
    rejection_reason text,
    workflow_template_id uuid,
    workflow_definition_id uuid,
    workflow_instance_id character varying(255),
    workflow_state jsonb DEFAULT '{}'::jsonb NOT NULL,
    instructions text
);


ALTER TABLE public.capex_proposals OWNER TO postgres;

--
-- Name: COLUMN capex_proposals.instructions; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.capex_proposals.instructions IS 'Implementation instructions and notes for approval';


--
-- Name: departments; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.departments (
    id uuid NOT NULL,
    code character varying(50) NOT NULL,
    name character varying(255) NOT NULL,
    description text,
    parent_department_id uuid,
    workspace_id uuid,
    cost_center character varying(100),
    budget_owner_email character varying(255),
    budget_approver_email character varying(255),
    is_active boolean DEFAULT true NOT NULL,
    requires_approval boolean DEFAULT true NOT NULL,
    max_auto_approval_amount integer,
    external_id character varying(100),
    custom_metadata text,
    account_id uuid NOT NULL,
    deleted_at timestamp with time zone,
    deleted_by uuid,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    created_by uuid,
    updated_by uuid
);


ALTER TABLE public.departments OWNER TO postgres;

--
-- Name: COLUMN departments.code; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.departments.code IS 'Unique department code (e.g., IT, FIN, OPS)';


--
-- Name: COLUMN departments.name; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.departments.name IS 'Full department name';


--
-- Name: COLUMN departments.parent_department_id; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.departments.parent_department_id IS 'Parent department for hierarchical structure';


--
-- Name: COLUMN departments.workspace_id; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.departments.workspace_id IS 'Associated workspace if department has one';


--
-- Name: COLUMN departments.cost_center; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.departments.cost_center IS 'Cost center code for accounting';


--
-- Name: COLUMN departments.budget_owner_email; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.departments.budget_owner_email IS 'Primary budget owner email';


--
-- Name: COLUMN departments.budget_approver_email; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.departments.budget_approver_email IS 'Budget approver email';


--
-- Name: COLUMN departments.requires_approval; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.departments.requires_approval IS 'Whether dept requires approval workflow';


--
-- Name: COLUMN departments.max_auto_approval_amount; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.departments.max_auto_approval_amount IS 'Max amount for auto-approval in base currency';


--
-- Name: COLUMN departments.external_id; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.departments.external_id IS 'ID from external system (ERP, etc.)';


--
-- Name: COLUMN departments.custom_metadata; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.departments.custom_metadata IS 'JSON metadata for custom fields';


--
-- Name: permissions; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.permissions (
    id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    created_by uuid,
    updated_by uuid,
    account_id uuid NOT NULL,
    name character varying(255) NOT NULL,
    description text
);


ALTER TABLE public.permissions OWNER TO postgres;

--
-- Name: roles; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.roles (
    id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    created_by uuid,
    updated_by uuid,
    name character varying(255) NOT NULL,
    display_name character varying(255),
    description text,
    account_id uuid,
    permissions jsonb DEFAULT '[]'::jsonb NOT NULL,
    parent_role_id uuid,
    approval_level integer,
    is_system boolean DEFAULT false NOT NULL,
    is_active boolean DEFAULT true NOT NULL
);


ALTER TABLE public.roles OWNER TO postgres;

--
-- Name: step_runs; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.step_runs (
    id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    created_by uuid,
    updated_by uuid,
    account_id uuid NOT NULL,
    workspace_id uuid NOT NULL,
    workflow_run_id uuid NOT NULL,
    group_id character varying(255) NOT NULL,
    step_id character varying(255) NOT NULL,
    step_name character varying(255) NOT NULL,
    step_type character varying(50) NOT NULL,
    agent_type character varying(50) NOT NULL,
    agent_engine character varying(50) NOT NULL,
    agent_config jsonb DEFAULT '{}'::jsonb NOT NULL,
    status character varying(20) NOT NULL,
    inputs jsonb DEFAULT '{}'::jsonb NOT NULL,
    outputs jsonb,
    error_message text,
    error_details jsonb,
    start_time timestamp with time zone,
    end_time timestamp with time zone,
    duration_ms integer,
    timeout_at timestamp with time zone,
    cost numeric(10,6),
    tokens_used integer,
    api_calls integer,
    retry_count integer DEFAULT 0 NOT NULL,
    max_retries integer DEFAULT 3 NOT NULL,
    retry_delay_seconds integer,
    assigned_to character varying[],
    assigned_at timestamp with time zone,
    completed_by uuid,
    decisions jsonb,
    metadata jsonb DEFAULT '{}'::jsonb NOT NULL
);


ALTER TABLE public.step_runs OWNER TO postgres;

--
-- Name: user_roles; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.user_roles (
    id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    created_by uuid,
    updated_by uuid,
    user_id uuid NOT NULL,
    role_id uuid NOT NULL,
    scope character varying(20) NOT NULL,
    account_id uuid,
    workspace_id uuid,
    assigned_by uuid,
    granted_by uuid,
    granted_at timestamp with time zone,
    expires_at timestamp with time zone,
    is_active boolean DEFAULT true NOT NULL,
    CONSTRAINT ck_user_role_scope_validity CHECK (((((scope)::text = 'GLOBAL'::text) AND (account_id IS NULL) AND (workspace_id IS NULL)) OR (((scope)::text = 'ACCOUNT'::text) AND (account_id IS NOT NULL) AND (workspace_id IS NULL)) OR (((scope)::text = 'WORKSPACE'::text) AND (account_id IS NOT NULL) AND (workspace_id IS NOT NULL))))
);


ALTER TABLE public.user_roles OWNER TO postgres;

--
-- Name: users; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.users (
    id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    created_by uuid,
    updated_by uuid,
    account_id uuid NOT NULL,
    deleted_at timestamp with time zone,
    deleted_by uuid,
    email character varying(255) NOT NULL,
    username character varying(100),
    password_hash character varying(255),
    first_name character varying(100) NOT NULL,
    last_name character varying(100) NOT NULL,
    display_name character varying(255),
    avatar_url character varying(500),
    status character varying(20) DEFAULT 'ACTIVE'::character varying NOT NULL,
    email_verified boolean DEFAULT false NOT NULL,
    last_login_at timestamp with time zone,
    last_login_ip character varying(45),
    failed_login_attempts integer DEFAULT 0 NOT NULL,
    locked_until timestamp with time zone,
    preferences jsonb DEFAULT '{}'::jsonb NOT NULL,
    notification_settings jsonb DEFAULT '{}'::jsonb NOT NULL,
    sso_provider character varying(50),
    sso_id character varying(255),
    metadata jsonb DEFAULT '{}'::jsonb NOT NULL
);


ALTER TABLE public.users OWNER TO postgres;

--
-- Name: workflow_definitions; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.workflow_definitions (
    id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    created_by uuid,
    updated_by uuid,
    account_id uuid NOT NULL,
    workspace_id uuid NOT NULL,
    deleted_at timestamp with time zone,
    deleted_by uuid,
    version character varying(20) DEFAULT '1.0.0'::character varying NOT NULL,
    is_current boolean DEFAULT false NOT NULL,
    published_at timestamp with time zone,
    published_by uuid,
    archived_at timestamp with time zone,
    archived_by uuid,
    archived_reason text,
    version_metadata jsonb DEFAULT '{}'::jsonb NOT NULL,
    version_status character varying(20) DEFAULT 'draft'::character varying NOT NULL,
    parent_version_id uuid,
    template_id uuid,
    slug character varying(255) NOT NULL,
    name character varying(255) NOT NULL,
    description text,
    domain character varying(50) NOT NULL,
    category character varying(100),
    is_active boolean DEFAULT true NOT NULL,
    definition jsonb NOT NULL,
    metadata jsonb DEFAULT '{}'::jsonb NOT NULL,
    purpose text,
    schema_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    context_schema jsonb,
    output_schema jsonb,
    agents jsonb DEFAULT '{}'::jsonb NOT NULL,
    config jsonb DEFAULT '{}'::jsonb NOT NULL,
    ui_config jsonb DEFAULT '{}'::jsonb NOT NULL,
    rules_applied jsonb,
    status character varying(20) DEFAULT 'draft'::character varying NOT NULL
);


ALTER TABLE public.workflow_definitions OWNER TO postgres;

--
-- Name: workflow_runs; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.workflow_runs (
    id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    created_by uuid,
    updated_by uuid,
    workflow_definition_id uuid NOT NULL,
    account_id uuid NOT NULL,
    workspace_id uuid NOT NULL,
    status character varying(20) NOT NULL,
    started_at timestamp with time zone,
    completed_at timestamp with time zone,
    context jsonb DEFAULT '{}'::jsonb NOT NULL,
    error text
);


ALTER TABLE public.workflow_runs OWNER TO postgres;

--
-- Name: workflow_templates; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.workflow_templates (
    id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    created_by uuid,
    updated_by uuid,
    version character varying(20) DEFAULT '1.0.0'::character varying NOT NULL,
    is_current boolean DEFAULT false NOT NULL,
    published_at timestamp with time zone,
    published_by uuid,
    archived_at timestamp with time zone,
    archived_by uuid,
    archived_reason text,
    version_metadata jsonb DEFAULT '{}'::jsonb NOT NULL,
    version_status character varying(20) DEFAULT 'draft'::character varying NOT NULL,
    parent_version_id uuid,
    name character varying(255) NOT NULL,
    description text,
    category character varying(100),
    is_public boolean DEFAULT false NOT NULL,
    template_config jsonb DEFAULT '{}'::jsonb NOT NULL
);


ALTER TABLE public.workflow_templates OWNER TO postgres;

--
-- Name: workspaces; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.workspaces (
    id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    created_by uuid,
    updated_by uuid,
    account_id uuid NOT NULL,
    deleted_at timestamp with time zone,
    deleted_by uuid,
    name character varying(255) NOT NULL,
    slug character varying(100) NOT NULL,
    description text,
    type character varying(50) DEFAULT 'TEAM'::character varying NOT NULL,
    display_name_override character varying(100),
    parent_id uuid
);


ALTER TABLE public.workspaces OWNER TO postgres;

--
-- Data for Name: accounts; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.accounts (id, created_at, updated_at, created_by, updated_by, deleted_at, deleted_by, name, slug, display_name, description, type, tax_id, industry, company_size, regulatory_region, primary_email, primary_phone, status, country, currency, timezone, language, subscription_tier, max_workspaces, max_users, ui_labels, settings, metadata) FROM stdin;
5fc7a57e-19d5-4a6a-98e9-4230bbfff6cb	2025-08-19 02:01:09.467829+00	2025-08-19 02:01:09.467829+00	\N	\N	\N	\N	Example Corporation	example-corp	Example Corporation	\N	BUSINESS	\N	\N	\N	\N	\N	\N	ACTIVE	IND	INR	Asia/Kolkata	en-US	trial	10	50	{}	{}	{}
\.


--
-- Data for Name: alembic_version; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.alembic_version (version_num) FROM stdin;
681b7c55fc9c
\.


--
-- Data for Name: aop_project_years; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.aop_project_years (id, created_at, updated_at, created_by, updated_by, account_id, deleted_at, deleted_by, project_id, fiscal_year, currency, exchange_rate, amount_in_currency, amount_in_base, planned, actuals_till_date, estimate, likely, approved) FROM stdin;
2591bda1-8d6c-4566-9f5e-b261481f5ed5	2025-08-19 02:01:55.131388+00	2025-08-19 02:01:55.131392+00	\N	\N	5fc7a57e-19d5-4a6a-98e9-4230bbfff6cb	\N	\N	be021033-8b44-4519-b85a-231809306de0	2025	INR	1.000000	\N	\N	0.00	0.00	0.00	0.00	2850.00
4b50635e-99e5-43b6-bff4-0f5658b85968	2025-08-19 02:01:55.131392+00	2025-08-19 02:01:55.131393+00	\N	\N	5fc7a57e-19d5-4a6a-98e9-4230bbfff6cb	\N	\N	be021033-8b44-4519-b85a-231809306de0	2026	INR	1.000000	\N	\N	2590.00	0.00	0.00	0.00	0.00
5d047559-3c4a-48f0-b997-30869158f859	2025-08-19 02:01:55.131393+00	2025-08-19 02:01:55.131393+00	\N	\N	5fc7a57e-19d5-4a6a-98e9-4230bbfff6cb	\N	\N	be021033-8b44-4519-b85a-231809306de0	2027	INR	1.000000	\N	\N	9230.00	0.00	0.00	0.00	0.00
a29d6862-9f56-43bb-a125-033d2b033867	2025-08-19 02:01:55.131394+00	2025-08-19 02:01:55.131394+00	\N	\N	5fc7a57e-19d5-4a6a-98e9-4230bbfff6cb	\N	\N	be021033-8b44-4519-b85a-231809306de0	2028	INR	1.000000	\N	\N	6640.00	0.00	0.00	0.00	0.00
986f470d-5e06-4de2-8332-4115cace43b4	2025-08-19 02:01:55.131394+00	2025-08-19 02:01:55.131394+00	\N	\N	5fc7a57e-19d5-4a6a-98e9-4230bbfff6cb	\N	\N	be021033-8b44-4519-b85a-231809306de0	2029	INR	1.000000	\N	\N	6640.00	0.00	0.00	0.00	0.00
2e572bfb-12ad-4c8c-8fe0-7c9033a69dab	2025-08-19 02:01:55.131395+00	2025-08-19 02:01:55.131395+00	\N	\N	5fc7a57e-19d5-4a6a-98e9-4230bbfff6cb	\N	\N	be021033-8b44-4519-b85a-231809306de0	2030	INR	1.000000	\N	\N	3640.00	0.00	0.00	0.00	0.00
8905e14e-7542-43d1-89c2-913c2afafaa2	2025-08-19 02:01:55.131395+00	2025-08-19 02:01:55.131395+00	\N	\N	5fc7a57e-19d5-4a6a-98e9-4230bbfff6cb	\N	\N	50bd8f59-0581-44e6-8168-e7243fa0aec3	2026	INR	1.000000	\N	\N	2500.00	0.00	0.00	0.00	0.00
8d1ccd73-5522-4c6a-be17-d65e616250a7	2025-08-19 02:01:55.131396+00	2025-08-19 02:01:55.131396+00	\N	\N	5fc7a57e-19d5-4a6a-98e9-4230bbfff6cb	\N	\N	50bd8f59-0581-44e6-8168-e7243fa0aec3	2027	INR	1.000000	\N	\N	5000.00	0.00	0.00	0.00	0.00
e3ab12a5-3da9-478e-84cc-a3f84a1ea897	2025-08-19 02:01:55.131396+00	2025-08-19 02:01:55.131396+00	\N	\N	5fc7a57e-19d5-4a6a-98e9-4230bbfff6cb	\N	\N	50bd8f59-0581-44e6-8168-e7243fa0aec3	2028	INR	1.000000	\N	\N	5000.00	0.00	0.00	0.00	0.00
67e23a4c-7d0b-467a-8312-5d2c5e2253c6	2025-08-19 02:01:55.131397+00	2025-08-19 02:01:55.131397+00	\N	\N	5fc7a57e-19d5-4a6a-98e9-4230bbfff6cb	\N	\N	50bd8f59-0581-44e6-8168-e7243fa0aec3	2029	INR	1.000000	\N	\N	5000.00	0.00	0.00	0.00	0.00
cfdc6498-cec1-42af-8121-a8620920b92a	2025-08-19 02:01:55.131397+00	2025-08-19 02:01:55.131397+00	\N	\N	5fc7a57e-19d5-4a6a-98e9-4230bbfff6cb	\N	\N	50bd8f59-0581-44e6-8168-e7243fa0aec3	2030	INR	1.000000	\N	\N	7500.00	0.00	0.00	0.00	0.00
4f311d09-eaeb-4724-8b8c-e1dc43d8bd66	2025-08-19 02:01:55.131398+00	2025-08-19 02:01:55.131398+00	\N	\N	5fc7a57e-19d5-4a6a-98e9-4230bbfff6cb	\N	\N	2395e85b-8d48-4056-a725-a8f881f18437	2028	INR	1.000000	\N	\N	5000.00	0.00	0.00	0.00	0.00
defd912a-9a4d-4ebc-a308-98836eb959fd	2025-08-19 02:01:55.131398+00	2025-08-19 02:01:55.131398+00	\N	\N	5fc7a57e-19d5-4a6a-98e9-4230bbfff6cb	\N	\N	2395e85b-8d48-4056-a725-a8f881f18437	2029	INR	1.000000	\N	\N	12000.00	0.00	0.00	0.00	0.00
058da5d7-61f0-402e-9e3a-955be2756e7d	2025-08-19 02:01:55.131398+00	2025-08-19 02:01:55.131399+00	\N	\N	5fc7a57e-19d5-4a6a-98e9-4230bbfff6cb	\N	\N	1f73cb72-a003-473a-a5b6-facaac7f7885	2025	INR	1.000000	\N	\N	0.00	0.00	0.00	0.00	18598.00
22e05ff7-2039-4139-8656-0081e25e6f38	2025-08-19 02:01:55.131399+00	2025-08-19 02:01:55.131399+00	\N	\N	5fc7a57e-19d5-4a6a-98e9-4230bbfff6cb	\N	\N	1f73cb72-a003-473a-a5b6-facaac7f7885	2026	INR	1.000000	\N	\N	1000.00	0.00	0.00	0.00	0.00
649397ee-fc81-40b9-bc21-8d90e9b4a730	2025-08-19 02:01:55.1314+00	2025-08-19 02:01:55.1314+00	\N	\N	5fc7a57e-19d5-4a6a-98e9-4230bbfff6cb	\N	\N	1f73cb72-a003-473a-a5b6-facaac7f7885	2027	INR	1.000000	\N	\N	4000.00	0.00	0.00	0.00	0.00
1d1d6138-644e-4239-9fc5-a20c05cee266	2025-08-19 02:01:55.1314+00	2025-08-19 02:01:55.1314+00	\N	\N	5fc7a57e-19d5-4a6a-98e9-4230bbfff6cb	\N	\N	1f73cb72-a003-473a-a5b6-facaac7f7885	2028	INR	1.000000	\N	\N	4000.00	0.00	0.00	0.00	0.00
0de3a1c1-2c04-4d27-9bd0-aa9f8036db2d	2025-08-19 02:01:55.131401+00	2025-08-19 02:01:55.131401+00	\N	\N	5fc7a57e-19d5-4a6a-98e9-4230bbfff6cb	\N	\N	1f73cb72-a003-473a-a5b6-facaac7f7885	2029	INR	1.000000	\N	\N	4000.00	0.00	0.00	0.00	0.00
e13fe86c-1190-4baf-87d9-61ada5600192	2025-08-19 02:01:55.131401+00	2025-08-19 02:01:55.131401+00	\N	\N	5fc7a57e-19d5-4a6a-98e9-4230bbfff6cb	\N	\N	1f73cb72-a003-473a-a5b6-facaac7f7885	2030	INR	1.000000	\N	\N	5500.00	0.00	0.00	0.00	0.00
0fd9bcf8-be2d-4ede-9c36-8782b9af1f97	2025-08-19 02:01:55.131402+00	2025-08-19 02:01:55.131402+00	\N	\N	5fc7a57e-19d5-4a6a-98e9-4230bbfff6cb	\N	\N	88aee36c-7c6b-4a1a-8642-673c64f1d6cb	2025	INR	1.000000	\N	\N	61.25	144.22	0.00	0.00	61.25
e072b8e0-d703-4ff1-918a-71dcb338ea7a	2025-08-19 02:01:55.131402+00	2025-08-19 02:01:55.131402+00	\N	\N	5fc7a57e-19d5-4a6a-98e9-4230bbfff6cb	\N	\N	88aee36c-7c6b-4a1a-8642-673c64f1d6cb	2026	INR	1.000000	\N	\N	1200.00	0.00	0.00	0.00	0.00
6cef4b52-b46d-4010-8170-268bf215731e	2025-08-19 02:01:55.131402+00	2025-08-19 02:01:55.131403+00	\N	\N	5fc7a57e-19d5-4a6a-98e9-4230bbfff6cb	\N	\N	88aee36c-7c6b-4a1a-8642-673c64f1d6cb	2027	INR	1.000000	\N	\N	1200.00	0.00	0.00	0.00	0.00
3931e9cd-ac90-49be-86f3-cee21383ff93	2025-08-19 02:01:55.131403+00	2025-08-19 02:01:55.131403+00	\N	\N	5fc7a57e-19d5-4a6a-98e9-4230bbfff6cb	\N	\N	88aee36c-7c6b-4a1a-8642-673c64f1d6cb	2028	INR	1.000000	\N	\N	1200.00	0.00	0.00	0.00	0.00
3e1bc3ed-1e51-4170-847e-ea91e8db3189	2025-08-19 02:01:55.131403+00	2025-08-19 02:01:55.131404+00	\N	\N	5fc7a57e-19d5-4a6a-98e9-4230bbfff6cb	\N	\N	88aee36c-7c6b-4a1a-8642-673c64f1d6cb	2029	INR	1.000000	\N	\N	1200.00	0.00	0.00	0.00	0.00
29e43a42-d9b7-4316-83cb-46f4f2f3455d	2025-08-19 02:01:55.131404+00	2025-08-19 02:01:55.131404+00	\N	\N	5fc7a57e-19d5-4a6a-98e9-4230bbfff6cb	\N	\N	88aee36c-7c6b-4a1a-8642-673c64f1d6cb	2030	INR	1.000000	\N	\N	1200.00	0.00	0.00	0.00	0.00
8f35f4d0-41d5-47ec-af4b-f0cbbe9a8c6f	2025-08-19 02:01:55.131404+00	2025-08-19 02:01:55.131405+00	\N	\N	5fc7a57e-19d5-4a6a-98e9-4230bbfff6cb	\N	\N	9c41c56d-04c8-43c7-8ee4-2be2a7f17de9	2026	INR	1.000000	\N	\N	1000.00	0.00	0.00	0.00	0.00
4d478e1e-ef16-4e8a-99d1-1343dabad7e1	2025-08-19 02:01:55.131405+00	2025-08-19 02:01:55.131405+00	\N	\N	5fc7a57e-19d5-4a6a-98e9-4230bbfff6cb	\N	\N	9c41c56d-04c8-43c7-8ee4-2be2a7f17de9	2027	INR	1.000000	\N	\N	1000.00	0.00	0.00	0.00	0.00
8e4990dd-6909-4f33-b64c-81c07ee20314	2025-08-19 02:01:55.131405+00	2025-08-19 02:01:55.131406+00	\N	\N	5fc7a57e-19d5-4a6a-98e9-4230bbfff6cb	\N	\N	9c41c56d-04c8-43c7-8ee4-2be2a7f17de9	2028	INR	1.000000	\N	\N	1000.00	0.00	0.00	0.00	0.00
9b51263f-ea55-4c1d-9170-30141e8db5c2	2025-08-19 02:01:55.131406+00	2025-08-19 02:01:55.131406+00	\N	\N	5fc7a57e-19d5-4a6a-98e9-4230bbfff6cb	\N	\N	9c41c56d-04c8-43c7-8ee4-2be2a7f17de9	2029	INR	1.000000	\N	\N	1000.00	0.00	0.00	0.00	0.00
b9402a14-bc58-44cf-853c-f9896b45e962	2025-08-19 02:01:55.131406+00	2025-08-19 02:01:55.131406+00	\N	\N	5fc7a57e-19d5-4a6a-98e9-4230bbfff6cb	\N	\N	9c41c56d-04c8-43c7-8ee4-2be2a7f17de9	2030	INR	1.000000	\N	\N	1000.00	0.00	0.00	0.00	0.00
\.


--
-- Data for Name: aop_projects; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.aop_projects (id, created_at, updated_at, created_by, updated_by, account_id, workspace_id, deleted_at, deleted_by, version, is_current, published_at, published_by, archived_at, archived_by, archived_reason, version_metadata, version_status, parent_version_id, department, project_no, name, description, type, nature, priority, category, io_wbs_issued, wbs_number, covered_in_mytp, status, department_id) FROM stdin;
be021033-8b44-4519-b85a-231809306de0	2025-08-19 02:01:55.128138+00	2025-08-19 02:01:55.128139+00	\N	\N	5fc7a57e-19d5-4a6a-98e9-4230bbfff6cb	7cbef60c-2048-41a8-8f24-35fb8ad30360	\N	\N	1	f	\N	\N	\N	\N	\N	{}	draft	\N	S & V	C100758	Body Scanners for PESC Area	78 No's As per BCAS circular 5/2019 for each CTX 02 no. of body scanners are required. Projecting of 16 for each year @ Rs. 4.15 cr	GROWTH	NEW	HIGH	Regulatory-Mandatory	f	\N	f	Delayed	74cf1205-39f3-459a-8636-ad203cfb78fc
50bd8f59-0581-44e6-8168-e7243fa0aec3	2025-08-19 02:01:55.12814+00	2025-08-19 02:01:55.12814+00	\N	\N	5fc7a57e-19d5-4a6a-98e9-4230bbfff6cb	7cbef60c-2048-41a8-8f24-35fb8ad30360	\N	\N	1	f	\N	\N	\N	\N	\N	{}	draft	\N	FMS	C100759	Township Redevelopment	Constructing modern residential towers to meet future housing demand while enhancing community amenities and infrastructure	GROWTH	Good to have / Cost Reduction / Productivity Linked	MEDIUM	Infrastructure Related-Sustenance	f	\N	f	Provisional	22d81fbb-3782-43d8-a84d-a95061c4413b
2395e85b-8d48-4056-a725-a8f881f18437	2025-08-19 02:01:55.128141+00	2025-08-19 02:01:55.128142+00	\N	\N	5fc7a57e-19d5-4a6a-98e9-4230bbfff6cb	7cbef60c-2048-41a8-8f24-35fb8ad30360	\N	\N	1	f	\N	\N	\N	\N	\N	{}	draft	\N	Non-Aero	C100761	MLCP	For construction of multi level car park	GROWTH	Revenue / Growth related - Aero / Non-Aero / Capacity	HIGH	Cityside-Capacity Enhancement	f	\N	f	Project for FY26	1878ca29-776a-42da-9b81-63c827ddad14
1f73cb72-a003-473a-a5b6-facaac7f7885	2025-08-19 02:01:55.128142+00	2025-08-19 02:01:55.128142+00	\N	\N	5fc7a57e-19d5-4a6a-98e9-4230bbfff6cb	7cbef60c-2048-41a8-8f24-35fb8ad30360	\N	\N	1	f	\N	\N	\N	\N	\N	{}	draft	\N	S & V	C100760	CTX Machine for PESC Area	As per BCAS circualar no. 02/2023 ,40 CTX required for entire PESC+transfer area. 08 no. of CTX is projecting every year @ Rs. 5 cr	GROWTH	NEW	HIGH	Regulatory-Mandatory	f	\N	f	Provisional	74cf1205-39f3-459a-8636-ad203cfb78fc
88aee36c-7c6b-4a1a-8642-673c64f1d6cb	2025-08-19 02:01:55.128143+00	2025-08-19 02:01:55.128143+00	\N	\N	5fc7a57e-19d5-4a6a-98e9-4230bbfff6cb	7cbef60c-2048-41a8-8f24-35fb8ad30360	\N	\N	1	f	\N	\N	\N	\N	\N	{}	draft	\N	IT	C100096	Enterprise IT Capex	Enterprise IT Capex	Approved in or before FY25 AOP	NEW	HIGH	Critical for Operations-Mandatory	f	\N	f	Work in Progress	8163a2ff-c124-4c9b-8d65-c5927cc20baf
9c41c56d-04c8-43c7-8ee4-2be2a7f17de9	2025-08-19 02:01:55.128144+00	2025-08-19 02:01:55.128144+00	\N	\N	5fc7a57e-19d5-4a6a-98e9-4230bbfff6cb	7cbef60c-2048-41a8-8f24-35fb8ad30360	\N	\N	1	f	\N	\N	\N	\N	\N	{}	draft	\N	CEO Office	C100764	Discretionary  Spend	To be incurred for miscellaneous works with approval of the CEO	GROWTH	Good to have / Cost Reduction / Productivity Linked	MEDIUM	Regulatory-Mandatory	f	\N	f	Addition	d14a27c3-dd90-4426-a52d-46d203a0267b
\.


--
-- Data for Name: aop_upload_history; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.aop_upload_history (id, created_at, updated_at, created_by, updated_by, account_id, deleted_at, deleted_by, filename, file_size, file_type, version, version_note, status, projects_created, projects_updated, projects_skipped, total_rows, error_count, errors, warnings, processing_time_ms, uploaded_by, metadata_json) FROM stdin;
5c667cb1-7c2a-4442-9cc1-f07885c58816	2025-08-19 02:01:55.135924	2025-08-19 02:01:55.135926	5e6acbc0-b336-4817-942a-3b70d52a0f0d	5e6acbc0-b336-4817-942a-3b70d52a0f0d	5fc7a57e-19d5-4a6a-98e9-4230bbfff6cb	\N	\N	Capex FY25 - Master 19.03.2025 V4.2.xlsx	167827	xlsx	1	Financial Year: 2025	success	6	0	0	6	0	null	null	115	5e6acbc0-b336-4817-942a-3b70d52a0f0d	{"fiscal_year": null, "base_currency": "INR"}
\.


--
-- Data for Name: approval_thresholds; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.approval_thresholds (id, created_at, updated_at, created_by, updated_by, account_id, workspace_id, deleted_at, deleted_by, min_amount, max_amount, approval_role, approval_level, approval_title, sla_hours, can_delegate, auto_approve_below, skip_if_budgeted, is_active, notification_template) FROM stdin;
\.


--
-- Data for Name: capex_attachments; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.capex_attachments (proposal_id, file_name, file_extension, mime_type, file_size, storage_path, storage_bucket, checksum, attachment_type, description, status, is_public, virus_scanned, virus_scan_result, uploaded_by, uploaded_at, download_count, last_accessed_at, expires_at, id, created_at, updated_at, created_by, updated_by, account_id, deleted_at, deleted_by) FROM stdin;
\.


--
-- Data for Name: capex_proposals; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.capex_proposals (id, created_at, updated_at, created_by, updated_by, account_id, workspace_id, deleted_at, deleted_by, version, is_current, published_at, published_by, archived_at, archived_by, archived_reason, version_metadata, version_status, parent_version_id, proposal_no, name, description, category, aop_project_id, currency, budget_requested, exchange_rate, budget_base, cost_breakdown, justification, payback_roi, priority, expected_completion_date, vendor_details, status, submitted_by, submitted_at, approved_by, approved_at, approval_notes, rejection_reason, workflow_template_id, workflow_definition_id, workflow_instance_id, workflow_state, instructions) FROM stdin;
84297d3b-3a55-4450-ba1b-0854801a7cc8	2025-08-19 02:02:50.0416+00	2025-08-19 02:09:54.674658+00	\N	\N	5fc7a57e-19d5-4a6a-98e9-4230bbfff6cb	7cbef60c-2048-41a8-8f24-35fb8ad30360	\N	\N	1.0.0	f	\N	\N	\N	\N	\N	{}	draft	\N	CPX-2025-08-HF9BV	Emergency Server Replacement	Urgent replacement of failed production servers to maintain business continuity and prevent revenue loss	unbudgeted	\N	INR	75000.00	1.000000	75000.00	{"hardware": {"FY24": 65000.0}, "warranty": {"FY24": 5000.0}, "installation": {"FY24": 5000.0}}	Critical production servers have failed unexpectedly. Immediate replacement required to maintain operations and prevent revenue loss estimated at $500K per day. This was not anticipated in the budget planning.	Prevents estimated 500K revenue loss per day of downtime. ROI within 1 week.	medium	\N	{}	pending_approval	5e6acbc0-b336-4817-942a-3b70d52a0f0d	2025-08-19 02:09:54.673722+00	\N	\N	\N	\N	\N	\N	\N	{}	\N
726f102e-1b8d-4ac7-a2b8-0ffe38246271	2025-08-19 02:13:58.133413+00	2025-08-19 02:15:02.488975+00	\N	\N	5fc7a57e-19d5-4a6a-98e9-4230bbfff6cb	7cbef60c-2048-41a8-8f24-35fb8ad30360	\N	\N	1.0.0	f	\N	\N	\N	\N	\N	{}	draft	\N	CPX-2025-08-164JP	Emergency Server Replacement	Urgent replacement of failed production servers to maintain business continuity and prevent revenue loss	unbudgeted	\N	INR	75000.00	1.000000	75000.00	{"hardware": {"FY24": 65000.0}, "warranty": {"FY24": 5000.0}, "installation": {"FY24": 5000.0}}	Critical production servers have failed unexpectedly. Immediate replacement required to maintain operations and prevent revenue loss estimated at $500K per day. This was not anticipated in the budget planning.	Prevents estimated 500K revenue loss per day of downtime. ROI within 1 week.	medium	\N	{}	pending_approval	5e6acbc0-b336-4817-942a-3b70d52a0f0d	2025-08-19 02:15:02.485051+00	\N	\N	\N	\N	\N	\N	\N	{}	\N
9cbb2e7f-a4ca-46d9-85d1-4b6b31364f47	2025-08-19 02:21:18.392393+00	2025-08-19 02:29:41.534433+00	\N	\N	5fc7a57e-19d5-4a6a-98e9-4230bbfff6cb	7cbef60c-2048-41a8-8f24-35fb8ad30360	\N	\N	1.0.0	f	\N	\N	\N	\N	\N	{}	draft	\N	CPX-2025-08-G2R9H	Emergency Server Replacement	Urgent replacement of failed production servers to maintain business continuity and prevent revenue loss	unbudgeted	\N	INR	75000.00	1.000000	75000.00	{"hardware": {"FY24": 65000.0}, "warranty": {"FY24": 5000.0}, "installation": {"FY24": 5000.0}}	Critical production servers have failed unexpectedly. Immediate replacement required to maintain operations and prevent revenue loss estimated at $500K per day. This was not anticipated in the budget planning.	Prevents estimated 500K revenue loss per day of downtime. ROI within 1 week.	medium	\N	{}	pending_approval	5e6acbc0-b336-4817-942a-3b70d52a0f0d	2025-08-19 02:29:41.52282+00	\N	\N	\N	\N	\N	\N	\N	{}	\N
c01c4da4-8b7d-45a8-9794-aed71ee5bae2	2025-08-19 02:40:26.52348+00	2025-08-19 02:40:26.523484+00	\N	\N	5fc7a57e-19d5-4a6a-98e9-4230bbfff6cb	7cbef60c-2048-41a8-8f24-35fb8ad30360	\N	\N	1.0.0	f	\N	\N	\N	\N	\N	{}	draft	\N	CPX-2025-08-XICNX	Server Infrastructure Upgrade	Upgrade development and testing servers	unbudgeted	\N	INR	50000.00	1.000000	50000.00	{}	Current servers are outdated and causing performance issues that impact development productivity	\N	high	\N	{}	draft	\N	\N	\N	\N	\N	\N	\N	\N	\N	{}	\N
\.


--
-- Data for Name: departments; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.departments (id, code, name, description, parent_department_id, workspace_id, cost_center, budget_owner_email, budget_approver_email, is_active, requires_approval, max_auto_approval_amount, external_id, custom_metadata, account_id, deleted_at, deleted_by, created_at, updated_at, created_by, updated_by) FROM stdin;
74cf1205-39f3-459a-8636-ad203cfb78fc	S & V	S & V	\N	\N	\N	\N	\N	\N	t	t	\N	\N	\N	5fc7a57e-19d5-4a6a-98e9-4230bbfff6cb	\N	\N	2025-08-19 02:01:55.11317+00	2025-08-19 02:01:55.113172+00	\N	\N
22d81fbb-3782-43d8-a84d-a95061c4413b	FMS	FMS	\N	\N	\N	\N	\N	\N	t	t	\N	\N	\N	5fc7a57e-19d5-4a6a-98e9-4230bbfff6cb	\N	\N	2025-08-19 02:01:55.117039+00	2025-08-19 02:01:55.11704+00	\N	\N
1878ca29-776a-42da-9b81-63c827ddad14	NON-AERO	Non-Aero	\N	\N	\N	\N	\N	\N	t	t	\N	\N	\N	5fc7a57e-19d5-4a6a-98e9-4230bbfff6cb	\N	\N	2025-08-19 02:01:55.11981+00	2025-08-19 02:01:55.119811+00	\N	\N
8163a2ff-c124-4c9b-8d65-c5927cc20baf	IT	IT	\N	\N	\N	\N	\N	\N	t	t	\N	\N	\N	5fc7a57e-19d5-4a6a-98e9-4230bbfff6cb	\N	\N	2025-08-19 02:01:55.123235+00	2025-08-19 02:01:55.123238+00	\N	\N
d14a27c3-dd90-4426-a52d-46d203a0267b	CEO OFFICE	CEO Office	\N	\N	\N	\N	\N	\N	t	t	\N	\N	\N	5fc7a57e-19d5-4a6a-98e9-4230bbfff6cb	\N	\N	2025-08-19 02:01:55.127046+00	2025-08-19 02:01:55.127047+00	\N	\N
\.


--
-- Data for Name: permissions; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.permissions (id, created_at, updated_at, created_by, updated_by, account_id, name, description) FROM stdin;
\.


--
-- Data for Name: roles; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.roles (id, created_at, updated_at, created_by, updated_by, name, display_name, description, account_id, permissions, parent_role_id, approval_level, is_system, is_active) FROM stdin;
784dbb0e-671a-4ea4-98af-f7c02d9b595b	2025-08-19 02:01:09.467829+00	2025-08-19 02:01:09.467829+00	\N	\N	Admin	Administrator	Full system access	5fc7a57e-19d5-4a6a-98e9-4230bbfff6cb	["*"]	\N	\N	f	t
\.


--
-- Data for Name: step_runs; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.step_runs (id, created_at, updated_at, created_by, updated_by, account_id, workspace_id, workflow_run_id, group_id, step_id, step_name, step_type, agent_type, agent_engine, agent_config, status, inputs, outputs, error_message, error_details, start_time, end_time, duration_ms, timeout_at, cost, tokens_used, api_calls, retry_count, max_retries, retry_delay_seconds, assigned_to, assigned_at, completed_by, decisions, metadata) FROM stdin;
\.


--
-- Data for Name: user_roles; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.user_roles (id, created_at, updated_at, created_by, updated_by, user_id, role_id, scope, account_id, workspace_id, assigned_by, granted_by, granted_at, expires_at, is_active) FROM stdin;
bd771e34-2471-442b-aa88-1a96ee7cbc91	2025-08-19 02:01:09.467829+00	2025-08-19 02:01:09.467829+00	\N	\N	5e6acbc0-b336-4817-942a-3b70d52a0f0d	784dbb0e-671a-4ea4-98af-f7c02d9b595b	ACCOUNT	5fc7a57e-19d5-4a6a-98e9-4230bbfff6cb	\N	\N	\N	\N	\N	t
\.


--
-- Data for Name: users; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.users (id, created_at, updated_at, created_by, updated_by, account_id, deleted_at, deleted_by, email, username, password_hash, first_name, last_name, display_name, avatar_url, status, email_verified, last_login_at, last_login_ip, failed_login_attempts, locked_until, preferences, notification_settings, sso_provider, sso_id, metadata) FROM stdin;
5e6acbc0-b336-4817-942a-3b70d52a0f0d	2025-08-19 02:01:09.467829+00	2025-08-19 02:01:40.003534+00	\N	\N	5fc7a57e-19d5-4a6a-98e9-4230bbfff6cb	\N	\N	test@example.com	testuser	$2a$06$zNuukO5/ascjBi84Pj7ZBeGZ8p3R5hVQFNlnPv3/kWCHr0on1uayS	Test	User	Test User	\N	ACTIVE	t	2025-08-19 02:01:40.002748+00	\N	0	\N	{}	{}	\N	\N	{}
\.


--
-- Data for Name: workflow_definitions; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.workflow_definitions (id, created_at, updated_at, created_by, updated_by, account_id, workspace_id, deleted_at, deleted_by, version, is_current, published_at, published_by, archived_at, archived_by, archived_reason, version_metadata, version_status, parent_version_id, template_id, slug, name, description, domain, category, is_active, definition, metadata, purpose, schema_json, context_schema, output_schema, agents, config, ui_config, rules_applied, status) FROM stdin;
\.


--
-- Data for Name: workflow_runs; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.workflow_runs (id, created_at, updated_at, created_by, updated_by, workflow_definition_id, account_id, workspace_id, status, started_at, completed_at, context, error) FROM stdin;
\.


--
-- Data for Name: workflow_templates; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.workflow_templates (id, created_at, updated_at, created_by, updated_by, version, is_current, published_at, published_by, archived_at, archived_by, archived_reason, version_metadata, version_status, parent_version_id, name, description, category, is_public, template_config) FROM stdin;
\.


--
-- Data for Name: workspaces; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.workspaces (id, created_at, updated_at, created_by, updated_by, account_id, deleted_at, deleted_by, name, slug, description, type, display_name_override, parent_id) FROM stdin;
7cbef60c-2048-41a8-8f24-35fb8ad30360	2025-08-19 02:01:09.467829+00	2025-08-19 02:01:09.467829+00	5e6acbc0-b336-4817-942a-3b70d52a0f0d	\N	5fc7a57e-19d5-4a6a-98e9-4230bbfff6cb	\N	\N	General	general	Default workspace	TEAM	\N	\N
\.


--
-- Name: accounts accounts_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.accounts
    ADD CONSTRAINT accounts_pkey PRIMARY KEY (id);


--
-- Name: accounts accounts_slug_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.accounts
    ADD CONSTRAINT accounts_slug_key UNIQUE (slug);


--
-- Name: accounts accounts_tax_id_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.accounts
    ADD CONSTRAINT accounts_tax_id_key UNIQUE (tax_id);


--
-- Name: alembic_version alembic_version_pkc; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.alembic_version
    ADD CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num);


--
-- Name: aop_project_years aop_project_years_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.aop_project_years
    ADD CONSTRAINT aop_project_years_pkey PRIMARY KEY (id);


--
-- Name: aop_projects aop_projects_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.aop_projects
    ADD CONSTRAINT aop_projects_pkey PRIMARY KEY (id);


--
-- Name: aop_upload_history aop_upload_history_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.aop_upload_history
    ADD CONSTRAINT aop_upload_history_pkey PRIMARY KEY (id);


--
-- Name: approval_thresholds approval_thresholds_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.approval_thresholds
    ADD CONSTRAINT approval_thresholds_pkey PRIMARY KEY (id);


--
-- Name: capex_attachments capex_attachments_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.capex_attachments
    ADD CONSTRAINT capex_attachments_pkey PRIMARY KEY (id);


--
-- Name: capex_proposals capex_proposals_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.capex_proposals
    ADD CONSTRAINT capex_proposals_pkey PRIMARY KEY (id);


--
-- Name: departments departments_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.departments
    ADD CONSTRAINT departments_pkey PRIMARY KEY (id);


--
-- Name: permissions permissions_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.permissions
    ADD CONSTRAINT permissions_pkey PRIMARY KEY (id);


--
-- Name: roles roles_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.roles
    ADD CONSTRAINT roles_pkey PRIMARY KEY (id);


--
-- Name: step_runs step_runs_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.step_runs
    ADD CONSTRAINT step_runs_pkey PRIMARY KEY (id);


--
-- Name: departments uq_department_code_per_account; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.departments
    ADD CONSTRAINT uq_department_code_per_account UNIQUE (account_id, code);


--
-- Name: aop_project_years uq_project_year; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.aop_project_years
    ADD CONSTRAINT uq_project_year UNIQUE (project_id, fiscal_year);


--
-- Name: approval_thresholds uq_threshold_level; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.approval_thresholds
    ADD CONSTRAINT uq_threshold_level UNIQUE (workspace_id, approval_level);


--
-- Name: approval_thresholds uq_threshold_range; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.approval_thresholds
    ADD CONSTRAINT uq_threshold_range UNIQUE (workspace_id, min_amount, max_amount);


--
-- Name: user_roles uq_user_role_scope; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.user_roles
    ADD CONSTRAINT uq_user_role_scope UNIQUE (user_id, role_id, account_id, workspace_id);


--
-- Name: workspaces uq_workspace_account_slug; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.workspaces
    ADD CONSTRAINT uq_workspace_account_slug UNIQUE (account_id, slug);


--
-- Name: user_roles user_roles_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.user_roles
    ADD CONSTRAINT user_roles_pkey PRIMARY KEY (id);


--
-- Name: users users_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_pkey PRIMARY KEY (id);


--
-- Name: workflow_definitions workflow_definitions_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.workflow_definitions
    ADD CONSTRAINT workflow_definitions_pkey PRIMARY KEY (id);


--
-- Name: workflow_runs workflow_runs_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.workflow_runs
    ADD CONSTRAINT workflow_runs_pkey PRIMARY KEY (id);


--
-- Name: workflow_templates workflow_templates_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.workflow_templates
    ADD CONSTRAINT workflow_templates_pkey PRIMARY KEY (id);


--
-- Name: workspaces workspaces_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.workspaces
    ADD CONSTRAINT workspaces_pkey PRIMARY KEY (id);


--
-- Name: idx_accounts_deleted_at; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_accounts_deleted_at ON public.accounts USING btree (deleted_at);


--
-- Name: idx_accounts_metadata_gin; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_accounts_metadata_gin ON public.accounts USING gin (metadata);


--
-- Name: idx_accounts_settings_gin; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_accounts_settings_gin ON public.accounts USING gin (settings);


--
-- Name: idx_accounts_slug; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_accounts_slug ON public.accounts USING btree (slug);


--
-- Name: idx_accounts_status; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_accounts_status ON public.accounts USING btree (status);


--
-- Name: idx_accounts_type; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_accounts_type ON public.accounts USING btree (type);


--
-- Name: idx_aop_projects_deleted_at; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_aop_projects_deleted_at ON public.aop_projects USING btree (deleted_at);


--
-- Name: idx_aop_projects_department; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_aop_projects_department ON public.aop_projects USING btree (department);


--
-- Name: idx_aop_projects_is_current; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_aop_projects_is_current ON public.aop_projects USING btree (is_current);


--
-- Name: idx_aop_projects_parent_version; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_aop_projects_parent_version ON public.aop_projects USING btree (parent_version_id);


--
-- Name: idx_aop_projects_version_status; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_aop_projects_version_status ON public.aop_projects USING btree (version_status);


--
-- Name: idx_aop_projects_workspace_code; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_aop_projects_workspace_code ON public.aop_projects USING btree (workspace_id, project_no);


--
-- Name: idx_capex_proposals_account_proposal_no; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_capex_proposals_account_proposal_no ON public.capex_proposals USING btree (account_id, proposal_no);


--
-- Name: idx_capex_proposals_account_status_category; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_capex_proposals_account_status_category ON public.capex_proposals USING btree (account_id, status, category);


--
-- Name: idx_capex_proposals_approved_at; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_capex_proposals_approved_at ON public.capex_proposals USING btree (approved_at);


--
-- Name: idx_capex_proposals_category; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_capex_proposals_category ON public.capex_proposals USING btree (category);


--
-- Name: idx_capex_proposals_deleted_at; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_capex_proposals_deleted_at ON public.capex_proposals USING btree (deleted_at);


--
-- Name: idx_capex_proposals_is_current; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_capex_proposals_is_current ON public.capex_proposals USING btree (is_current);


--
-- Name: idx_capex_proposals_parent_version; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_capex_proposals_parent_version ON public.capex_proposals USING btree (parent_version_id);


--
-- Name: idx_capex_proposals_status; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_capex_proposals_status ON public.capex_proposals USING btree (status);


--
-- Name: idx_capex_proposals_submitted_at; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_capex_proposals_submitted_at ON public.capex_proposals USING btree (submitted_at);


--
-- Name: idx_capex_proposals_version_status; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_capex_proposals_version_status ON public.capex_proposals USING btree (version_status);


--
-- Name: idx_capex_proposals_workflow_state_gin; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_capex_proposals_workflow_state_gin ON public.capex_proposals USING gin (workflow_state);


--
-- Name: idx_permissions_account_id; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_permissions_account_id ON public.permissions USING btree (account_id);


--
-- Name: idx_roles_account_id; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_roles_account_id ON public.roles USING btree (account_id);


--
-- Name: idx_roles_is_active; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_roles_is_active ON public.roles USING btree (is_active);


--
-- Name: idx_roles_is_system; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_roles_is_system ON public.roles USING btree (is_system);


--
-- Name: idx_roles_permissions_gin; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_roles_permissions_gin ON public.roles USING gin (permissions);


--
-- Name: idx_step_runs_end_time; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_step_runs_end_time ON public.step_runs USING btree (end_time);


--
-- Name: idx_step_runs_start_time; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_step_runs_start_time ON public.step_runs USING btree (start_time);


--
-- Name: idx_step_runs_step_type; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_step_runs_step_type ON public.step_runs USING btree (step_type);


--
-- Name: idx_step_runs_workflow_status; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_step_runs_workflow_status ON public.step_runs USING btree (workflow_run_id, status);


--
-- Name: idx_user_roles_expires_at; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_user_roles_expires_at ON public.user_roles USING btree (expires_at);


--
-- Name: idx_user_roles_is_active; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_user_roles_is_active ON public.user_roles USING btree (is_active);


--
-- Name: idx_user_roles_role_id; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_user_roles_role_id ON public.user_roles USING btree (role_id);


--
-- Name: idx_user_roles_scope_active; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_user_roles_scope_active ON public.user_roles USING btree (scope, is_active);


--
-- Name: idx_user_roles_user_id; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_user_roles_user_id ON public.user_roles USING btree (user_id);


--
-- Name: idx_users_account_email; Type: INDEX; Schema: public; Owner: postgres
--

CREATE UNIQUE INDEX idx_users_account_email ON public.users USING btree (account_id, email);


--
-- Name: idx_users_account_username; Type: INDEX; Schema: public; Owner: postgres
--

CREATE UNIQUE INDEX idx_users_account_username ON public.users USING btree (account_id, username);


--
-- Name: idx_users_deleted_at; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_users_deleted_at ON public.users USING btree (deleted_at);


--
-- Name: idx_users_last_login_at; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_users_last_login_at ON public.users USING btree (last_login_at);


--
-- Name: idx_users_metadata_gin; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_users_metadata_gin ON public.users USING gin (metadata);


--
-- Name: idx_users_notification_settings_gin; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_users_notification_settings_gin ON public.users USING gin (notification_settings);


--
-- Name: idx_users_preferences_gin; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_users_preferences_gin ON public.users USING gin (preferences);


--
-- Name: idx_users_sso_provider_id; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_users_sso_provider_id ON public.users USING btree (sso_provider, sso_id);


--
-- Name: idx_users_status; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_users_status ON public.users USING btree (status);


--
-- Name: idx_workflow_def_account_status; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_workflow_def_account_status ON public.workflow_definitions USING btree (account_id, status);


--
-- Name: idx_workflow_definitions_category; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_workflow_definitions_category ON public.workflow_definitions USING btree (category);


--
-- Name: idx_workflow_definitions_definition_gin; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_workflow_definitions_definition_gin ON public.workflow_definitions USING gin (definition);


--
-- Name: idx_workflow_definitions_deleted_at; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_workflow_definitions_deleted_at ON public.workflow_definitions USING btree (deleted_at);


--
-- Name: idx_workflow_definitions_is_active; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_workflow_definitions_is_active ON public.workflow_definitions USING btree (is_active);


--
-- Name: idx_workflow_definitions_is_current; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_workflow_definitions_is_current ON public.workflow_definitions USING btree (is_current);


--
-- Name: idx_workflow_definitions_metadata_gin; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_workflow_definitions_metadata_gin ON public.workflow_definitions USING gin (metadata);


--
-- Name: idx_workflow_definitions_version; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_workflow_definitions_version ON public.workflow_definitions USING btree (version);


--
-- Name: idx_workflow_definitions_workspace_name; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_workflow_definitions_workspace_name ON public.workflow_definitions USING btree (workspace_id, name);


--
-- Name: idx_workflow_runs_completed_at; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_workflow_runs_completed_at ON public.workflow_runs USING btree (completed_at);


--
-- Name: idx_workflow_runs_context_gin; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_workflow_runs_context_gin ON public.workflow_runs USING gin (context);


--
-- Name: idx_workflow_runs_started_at; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_workflow_runs_started_at ON public.workflow_runs USING btree (started_at);


--
-- Name: idx_workflow_runs_status; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_workflow_runs_status ON public.workflow_runs USING btree (status);


--
-- Name: idx_workflow_runs_workspace_status; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_workflow_runs_workspace_status ON public.workflow_runs USING btree (workspace_id, status);


--
-- Name: idx_workflow_templates_category; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_workflow_templates_category ON public.workflow_templates USING btree (category);


--
-- Name: idx_workflow_templates_config_gin; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_workflow_templates_config_gin ON public.workflow_templates USING gin (template_config);


--
-- Name: idx_workflow_templates_is_current; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_workflow_templates_is_current ON public.workflow_templates USING btree (is_current);


--
-- Name: idx_workflow_templates_is_public; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_workflow_templates_is_public ON public.workflow_templates USING btree (is_public);


--
-- Name: idx_workflow_templates_name_version; Type: INDEX; Schema: public; Owner: postgres
--

CREATE UNIQUE INDEX idx_workflow_templates_name_version ON public.workflow_templates USING btree (name, version);


--
-- Name: idx_workflow_templates_version; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_workflow_templates_version ON public.workflow_templates USING btree (version);


--
-- Name: idx_workspaces_account_id; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_workspaces_account_id ON public.workspaces USING btree (account_id);


--
-- Name: idx_workspaces_deleted_at; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_workspaces_deleted_at ON public.workspaces USING btree (deleted_at);


--
-- Name: ix_aop_project_status; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_aop_project_status ON public.aop_projects USING btree (status);


--
-- Name: ix_aop_projects_department; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_aop_projects_department ON public.aop_projects USING btree (department_id);


--
-- Name: ix_aop_upload_history_account_id; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_aop_upload_history_account_id ON public.aop_upload_history USING btree (account_id);


--
-- Name: ix_aop_upload_history_created_at; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_aop_upload_history_created_at ON public.aop_upload_history USING btree (created_at);


--
-- Name: ix_aop_upload_history_status; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_aop_upload_history_status ON public.aop_upload_history USING btree (status);


--
-- Name: ix_aop_upload_history_uploaded_by; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_aop_upload_history_uploaded_by ON public.aop_upload_history USING btree (uploaded_by);


--
-- Name: ix_capex_attachments_account_id; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_capex_attachments_account_id ON public.capex_attachments USING btree (account_id);


--
-- Name: ix_capex_attachments_created_by; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_capex_attachments_created_by ON public.capex_attachments USING btree (created_by);


--
-- Name: ix_capex_attachments_deleted_at; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_capex_attachments_deleted_at ON public.capex_attachments USING btree (deleted_at);


--
-- Name: ix_capex_attachments_proposal; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_capex_attachments_proposal ON public.capex_attachments USING btree (proposal_id);


--
-- Name: ix_capex_attachments_status; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_capex_attachments_status ON public.capex_attachments USING btree (status);


--
-- Name: ix_capex_attachments_type; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_capex_attachments_type ON public.capex_attachments USING btree (attachment_type);


--
-- Name: ix_capex_attachments_updated_by; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_capex_attachments_updated_by ON public.capex_attachments USING btree (updated_by);


--
-- Name: ix_capex_proposals_account_status; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_capex_proposals_account_status ON public.capex_proposals USING btree (account_id, status);


--
-- Name: ix_capex_proposals_aop_project; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_capex_proposals_aop_project ON public.capex_proposals USING btree (aop_project_id);


--
-- Name: ix_capex_proposals_proposal_no; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_capex_proposals_proposal_no ON public.capex_proposals USING btree (proposal_no);


--
-- Name: ix_capex_proposals_submitted_by; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_capex_proposals_submitted_by ON public.capex_proposals USING btree (submitted_by);


--
-- Name: ix_capex_proposals_version; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_capex_proposals_version ON public.capex_proposals USING btree (version);


--
-- Name: ix_department_account_name; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_department_account_name ON public.departments USING btree (account_id, name);


--
-- Name: ix_department_workspace; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_department_workspace ON public.departments USING btree (workspace_id);


--
-- Name: ix_project_year_fiscal; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_project_year_fiscal ON public.aop_project_years USING btree (fiscal_year);


--
-- Name: ix_threshold_active; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_threshold_active ON public.approval_thresholds USING btree (is_active);


--
-- Name: ix_threshold_workspace_amount; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_threshold_workspace_amount ON public.approval_thresholds USING btree (workspace_id, min_amount, max_amount);


--
-- Name: aop_project_years aop_project_years_account_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.aop_project_years
    ADD CONSTRAINT aop_project_years_account_id_fkey FOREIGN KEY (account_id) REFERENCES public.accounts(id) ON DELETE CASCADE;


--
-- Name: aop_project_years aop_project_years_project_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.aop_project_years
    ADD CONSTRAINT aop_project_years_project_id_fkey FOREIGN KEY (project_id) REFERENCES public.aop_projects(id) ON DELETE CASCADE;


--
-- Name: aop_projects aop_projects_account_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.aop_projects
    ADD CONSTRAINT aop_projects_account_id_fkey FOREIGN KEY (account_id) REFERENCES public.accounts(id) ON DELETE CASCADE;


--
-- Name: aop_projects aop_projects_workspace_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.aop_projects
    ADD CONSTRAINT aop_projects_workspace_id_fkey FOREIGN KEY (workspace_id) REFERENCES public.workspaces(id) ON DELETE CASCADE;


--
-- Name: aop_upload_history aop_upload_history_account_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.aop_upload_history
    ADD CONSTRAINT aop_upload_history_account_id_fkey FOREIGN KEY (account_id) REFERENCES public.accounts(id);


--
-- Name: aop_upload_history aop_upload_history_uploaded_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.aop_upload_history
    ADD CONSTRAINT aop_upload_history_uploaded_by_fkey FOREIGN KEY (uploaded_by) REFERENCES public.users(id);


--
-- Name: approval_thresholds approval_thresholds_account_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.approval_thresholds
    ADD CONSTRAINT approval_thresholds_account_id_fkey FOREIGN KEY (account_id) REFERENCES public.accounts(id) ON DELETE CASCADE;


--
-- Name: approval_thresholds approval_thresholds_workspace_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.approval_thresholds
    ADD CONSTRAINT approval_thresholds_workspace_id_fkey FOREIGN KEY (workspace_id) REFERENCES public.workspaces(id) ON DELETE CASCADE;


--
-- Name: capex_attachments capex_attachments_account_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.capex_attachments
    ADD CONSTRAINT capex_attachments_account_id_fkey FOREIGN KEY (account_id) REFERENCES public.accounts(id);


--
-- Name: capex_attachments capex_attachments_proposal_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.capex_attachments
    ADD CONSTRAINT capex_attachments_proposal_id_fkey FOREIGN KEY (proposal_id) REFERENCES public.capex_proposals(id) ON DELETE CASCADE;


--
-- Name: capex_attachments capex_attachments_uploaded_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.capex_attachments
    ADD CONSTRAINT capex_attachments_uploaded_by_fkey FOREIGN KEY (uploaded_by) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: capex_proposals capex_proposals_account_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.capex_proposals
    ADD CONSTRAINT capex_proposals_account_id_fkey FOREIGN KEY (account_id) REFERENCES public.accounts(id) ON DELETE CASCADE;


--
-- Name: capex_proposals capex_proposals_aop_project_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.capex_proposals
    ADD CONSTRAINT capex_proposals_aop_project_id_fkey FOREIGN KEY (aop_project_id) REFERENCES public.aop_projects(id);


--
-- Name: capex_proposals capex_proposals_approved_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.capex_proposals
    ADD CONSTRAINT capex_proposals_approved_by_fkey FOREIGN KEY (approved_by) REFERENCES public.users(id);


--
-- Name: capex_proposals capex_proposals_submitted_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.capex_proposals
    ADD CONSTRAINT capex_proposals_submitted_by_fkey FOREIGN KEY (submitted_by) REFERENCES public.users(id);


--
-- Name: capex_proposals capex_proposals_workspace_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.capex_proposals
    ADD CONSTRAINT capex_proposals_workspace_id_fkey FOREIGN KEY (workspace_id) REFERENCES public.workspaces(id) ON DELETE CASCADE;


--
-- Name: departments departments_account_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.departments
    ADD CONSTRAINT departments_account_id_fkey FOREIGN KEY (account_id) REFERENCES public.accounts(id) ON DELETE CASCADE;


--
-- Name: departments departments_created_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.departments
    ADD CONSTRAINT departments_created_by_fkey FOREIGN KEY (created_by) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: departments departments_deleted_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.departments
    ADD CONSTRAINT departments_deleted_by_fkey FOREIGN KEY (deleted_by) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: departments departments_parent_department_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.departments
    ADD CONSTRAINT departments_parent_department_id_fkey FOREIGN KEY (parent_department_id) REFERENCES public.departments(id) ON DELETE SET NULL;


--
-- Name: departments departments_updated_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.departments
    ADD CONSTRAINT departments_updated_by_fkey FOREIGN KEY (updated_by) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: departments departments_workspace_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.departments
    ADD CONSTRAINT departments_workspace_id_fkey FOREIGN KEY (workspace_id) REFERENCES public.workspaces(id) ON DELETE SET NULL;


--
-- Name: accounts fk_accounts_created_by; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.accounts
    ADD CONSTRAINT fk_accounts_created_by FOREIGN KEY (created_by) REFERENCES public.users(id);


--
-- Name: accounts fk_accounts_deleted_by; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.accounts
    ADD CONSTRAINT fk_accounts_deleted_by FOREIGN KEY (deleted_by) REFERENCES public.users(id);


--
-- Name: accounts fk_accounts_updated_by; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.accounts
    ADD CONSTRAINT fk_accounts_updated_by FOREIGN KEY (updated_by) REFERENCES public.users(id);


--
-- Name: aop_projects fk_aop_projects_archived_by; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.aop_projects
    ADD CONSTRAINT fk_aop_projects_archived_by FOREIGN KEY (archived_by) REFERENCES public.users(id);


--
-- Name: aop_projects fk_aop_projects_created_by; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.aop_projects
    ADD CONSTRAINT fk_aop_projects_created_by FOREIGN KEY (created_by) REFERENCES public.users(id);


--
-- Name: aop_projects fk_aop_projects_deleted_by; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.aop_projects
    ADD CONSTRAINT fk_aop_projects_deleted_by FOREIGN KEY (deleted_by) REFERENCES public.users(id);


--
-- Name: aop_projects fk_aop_projects_department; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.aop_projects
    ADD CONSTRAINT fk_aop_projects_department FOREIGN KEY (department_id) REFERENCES public.departments(id) ON DELETE SET NULL;


--
-- Name: aop_projects fk_aop_projects_published_by; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.aop_projects
    ADD CONSTRAINT fk_aop_projects_published_by FOREIGN KEY (published_by) REFERENCES public.users(id);


--
-- Name: aop_projects fk_aop_projects_updated_by; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.aop_projects
    ADD CONSTRAINT fk_aop_projects_updated_by FOREIGN KEY (updated_by) REFERENCES public.users(id);


--
-- Name: capex_proposals fk_capex_proposals_archived_by; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.capex_proposals
    ADD CONSTRAINT fk_capex_proposals_archived_by FOREIGN KEY (archived_by) REFERENCES public.users(id);


--
-- Name: capex_proposals fk_capex_proposals_created_by; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.capex_proposals
    ADD CONSTRAINT fk_capex_proposals_created_by FOREIGN KEY (created_by) REFERENCES public.users(id);


--
-- Name: capex_proposals fk_capex_proposals_deleted_by; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.capex_proposals
    ADD CONSTRAINT fk_capex_proposals_deleted_by FOREIGN KEY (deleted_by) REFERENCES public.users(id);


--
-- Name: capex_proposals fk_capex_proposals_published_by; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.capex_proposals
    ADD CONSTRAINT fk_capex_proposals_published_by FOREIGN KEY (published_by) REFERENCES public.users(id);


--
-- Name: capex_proposals fk_capex_proposals_updated_by; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.capex_proposals
    ADD CONSTRAINT fk_capex_proposals_updated_by FOREIGN KEY (updated_by) REFERENCES public.users(id);


--
-- Name: permissions fk_permissions_created_by; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.permissions
    ADD CONSTRAINT fk_permissions_created_by FOREIGN KEY (created_by) REFERENCES public.users(id);


--
-- Name: permissions fk_permissions_updated_by; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.permissions
    ADD CONSTRAINT fk_permissions_updated_by FOREIGN KEY (updated_by) REFERENCES public.users(id);


--
-- Name: roles fk_roles_created_by; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.roles
    ADD CONSTRAINT fk_roles_created_by FOREIGN KEY (created_by) REFERENCES public.users(id);


--
-- Name: roles fk_roles_updated_by; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.roles
    ADD CONSTRAINT fk_roles_updated_by FOREIGN KEY (updated_by) REFERENCES public.users(id);


--
-- Name: step_runs fk_step_runs_created_by; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.step_runs
    ADD CONSTRAINT fk_step_runs_created_by FOREIGN KEY (created_by) REFERENCES public.users(id);


--
-- Name: step_runs fk_step_runs_updated_by; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.step_runs
    ADD CONSTRAINT fk_step_runs_updated_by FOREIGN KEY (updated_by) REFERENCES public.users(id);


--
-- Name: user_roles fk_user_roles_created_by; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.user_roles
    ADD CONSTRAINT fk_user_roles_created_by FOREIGN KEY (created_by) REFERENCES public.users(id);


--
-- Name: user_roles fk_user_roles_updated_by; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.user_roles
    ADD CONSTRAINT fk_user_roles_updated_by FOREIGN KEY (updated_by) REFERENCES public.users(id);


--
-- Name: users fk_users_created_by; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT fk_users_created_by FOREIGN KEY (created_by) REFERENCES public.users(id);


--
-- Name: users fk_users_deleted_by; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT fk_users_deleted_by FOREIGN KEY (deleted_by) REFERENCES public.users(id);


--
-- Name: users fk_users_updated_by; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT fk_users_updated_by FOREIGN KEY (updated_by) REFERENCES public.users(id);


--
-- Name: workflow_definitions fk_workflow_definitions_archived_by; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.workflow_definitions
    ADD CONSTRAINT fk_workflow_definitions_archived_by FOREIGN KEY (archived_by) REFERENCES public.users(id);


--
-- Name: workflow_definitions fk_workflow_definitions_created_by; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.workflow_definitions
    ADD CONSTRAINT fk_workflow_definitions_created_by FOREIGN KEY (created_by) REFERENCES public.users(id);


--
-- Name: workflow_definitions fk_workflow_definitions_deleted_by; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.workflow_definitions
    ADD CONSTRAINT fk_workflow_definitions_deleted_by FOREIGN KEY (deleted_by) REFERENCES public.users(id);


--
-- Name: workflow_definitions fk_workflow_definitions_published_by; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.workflow_definitions
    ADD CONSTRAINT fk_workflow_definitions_published_by FOREIGN KEY (published_by) REFERENCES public.users(id);


--
-- Name: workflow_definitions fk_workflow_definitions_updated_by; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.workflow_definitions
    ADD CONSTRAINT fk_workflow_definitions_updated_by FOREIGN KEY (updated_by) REFERENCES public.users(id);


--
-- Name: workflow_runs fk_workflow_runs_created_by; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.workflow_runs
    ADD CONSTRAINT fk_workflow_runs_created_by FOREIGN KEY (created_by) REFERENCES public.users(id);


--
-- Name: workflow_runs fk_workflow_runs_updated_by; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.workflow_runs
    ADD CONSTRAINT fk_workflow_runs_updated_by FOREIGN KEY (updated_by) REFERENCES public.users(id);


--
-- Name: workflow_templates fk_workflow_templates_archived_by; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.workflow_templates
    ADD CONSTRAINT fk_workflow_templates_archived_by FOREIGN KEY (archived_by) REFERENCES public.users(id);


--
-- Name: workflow_templates fk_workflow_templates_created_by; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.workflow_templates
    ADD CONSTRAINT fk_workflow_templates_created_by FOREIGN KEY (created_by) REFERENCES public.users(id);


--
-- Name: workflow_templates fk_workflow_templates_published_by; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.workflow_templates
    ADD CONSTRAINT fk_workflow_templates_published_by FOREIGN KEY (published_by) REFERENCES public.users(id);


--
-- Name: workflow_templates fk_workflow_templates_updated_by; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.workflow_templates
    ADD CONSTRAINT fk_workflow_templates_updated_by FOREIGN KEY (updated_by) REFERENCES public.users(id);


--
-- Name: workspaces fk_workspaces_created_by; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.workspaces
    ADD CONSTRAINT fk_workspaces_created_by FOREIGN KEY (created_by) REFERENCES public.users(id);


--
-- Name: workspaces fk_workspaces_deleted_by; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.workspaces
    ADD CONSTRAINT fk_workspaces_deleted_by FOREIGN KEY (deleted_by) REFERENCES public.users(id);


--
-- Name: workspaces fk_workspaces_updated_by; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.workspaces
    ADD CONSTRAINT fk_workspaces_updated_by FOREIGN KEY (updated_by) REFERENCES public.users(id);


--
-- Name: permissions permissions_account_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.permissions
    ADD CONSTRAINT permissions_account_id_fkey FOREIGN KEY (account_id) REFERENCES public.accounts(id) ON DELETE CASCADE;


--
-- Name: roles roles_account_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.roles
    ADD CONSTRAINT roles_account_id_fkey FOREIGN KEY (account_id) REFERENCES public.accounts(id) ON DELETE CASCADE;


--
-- Name: roles roles_parent_role_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.roles
    ADD CONSTRAINT roles_parent_role_id_fkey FOREIGN KEY (parent_role_id) REFERENCES public.roles(id);


--
-- Name: step_runs step_runs_account_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.step_runs
    ADD CONSTRAINT step_runs_account_id_fkey FOREIGN KEY (account_id) REFERENCES public.accounts(id) ON DELETE CASCADE;


--
-- Name: step_runs step_runs_completed_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.step_runs
    ADD CONSTRAINT step_runs_completed_by_fkey FOREIGN KEY (completed_by) REFERENCES public.users(id);


--
-- Name: step_runs step_runs_workflow_run_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.step_runs
    ADD CONSTRAINT step_runs_workflow_run_id_fkey FOREIGN KEY (workflow_run_id) REFERENCES public.workflow_runs(id) ON DELETE CASCADE;


--
-- Name: step_runs step_runs_workspace_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.step_runs
    ADD CONSTRAINT step_runs_workspace_id_fkey FOREIGN KEY (workspace_id) REFERENCES public.workspaces(id) ON DELETE CASCADE;


--
-- Name: user_roles user_roles_account_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.user_roles
    ADD CONSTRAINT user_roles_account_id_fkey FOREIGN KEY (account_id) REFERENCES public.accounts(id) ON DELETE CASCADE;


--
-- Name: user_roles user_roles_assigned_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.user_roles
    ADD CONSTRAINT user_roles_assigned_by_fkey FOREIGN KEY (assigned_by) REFERENCES public.users(id);


--
-- Name: user_roles user_roles_granted_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.user_roles
    ADD CONSTRAINT user_roles_granted_by_fkey FOREIGN KEY (granted_by) REFERENCES public.users(id);


--
-- Name: user_roles user_roles_role_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.user_roles
    ADD CONSTRAINT user_roles_role_id_fkey FOREIGN KEY (role_id) REFERENCES public.roles(id) ON DELETE CASCADE;


--
-- Name: user_roles user_roles_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.user_roles
    ADD CONSTRAINT user_roles_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: user_roles user_roles_workspace_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.user_roles
    ADD CONSTRAINT user_roles_workspace_id_fkey FOREIGN KEY (workspace_id) REFERENCES public.workspaces(id) ON DELETE CASCADE;


--
-- Name: users users_account_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_account_id_fkey FOREIGN KEY (account_id) REFERENCES public.accounts(id) ON DELETE CASCADE;


--
-- Name: workflow_definitions workflow_definitions_account_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.workflow_definitions
    ADD CONSTRAINT workflow_definitions_account_id_fkey FOREIGN KEY (account_id) REFERENCES public.accounts(id) ON DELETE CASCADE;


--
-- Name: workflow_definitions workflow_definitions_template_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.workflow_definitions
    ADD CONSTRAINT workflow_definitions_template_id_fkey FOREIGN KEY (template_id) REFERENCES public.workflow_templates(id);


--
-- Name: workflow_definitions workflow_definitions_workspace_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.workflow_definitions
    ADD CONSTRAINT workflow_definitions_workspace_id_fkey FOREIGN KEY (workspace_id) REFERENCES public.workspaces(id) ON DELETE CASCADE;


--
-- Name: workflow_runs workflow_runs_account_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.workflow_runs
    ADD CONSTRAINT workflow_runs_account_id_fkey FOREIGN KEY (account_id) REFERENCES public.accounts(id) ON DELETE CASCADE;


--
-- Name: workflow_runs workflow_runs_workflow_definition_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.workflow_runs
    ADD CONSTRAINT workflow_runs_workflow_definition_id_fkey FOREIGN KEY (workflow_definition_id) REFERENCES public.workflow_definitions(id);


--
-- Name: workflow_runs workflow_runs_workspace_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.workflow_runs
    ADD CONSTRAINT workflow_runs_workspace_id_fkey FOREIGN KEY (workspace_id) REFERENCES public.workspaces(id) ON DELETE CASCADE;


--
-- Name: workspaces workspaces_account_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.workspaces
    ADD CONSTRAINT workspaces_account_id_fkey FOREIGN KEY (account_id) REFERENCES public.accounts(id) ON DELETE CASCADE;


--
-- Name: workspaces workspaces_parent_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.workspaces
    ADD CONSTRAINT workspaces_parent_id_fkey FOREIGN KEY (parent_id) REFERENCES public.workspaces(id);


--
-- PostgreSQL database dump complete
--

