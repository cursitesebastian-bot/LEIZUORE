"""initial schema: every table of the ZOURE data model (docs/api-contract.md section B)

Revision ID: 0001
Revises: 
Create Date: 2026-11-28 00:26:34.508660
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('hosts',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('name', sa.String(length=120), nullable=False),
    sa.Column('type', sa.Enum('organizer', 'venue', 'restaurant', 'gym_studio', 'individual', name='type', native_enum=False, create_constraint=True, length=24), nullable=False),
    sa.Column('slug', sa.String(length=140), nullable=False),
    sa.Column('logo_url', sa.String(length=500), nullable=True),
    sa.Column('bio', sa.String(length=500), nullable=True),
    sa.Column('phone', sa.String(length=20), nullable=True),
    sa.Column('social_links', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=False),
    sa.Column('address', sa.String(length=300), nullable=True),
    sa.Column('lat', sa.Float(), nullable=True),
    sa.Column('lng', sa.Float(), nullable=True),
    sa.Column('verification_status', sa.Enum('none', 'pending', 'verified', 'rejected', name='verification_status', native_enum=False, create_constraint=True, length=24), nullable=False),
    sa.Column('verification_doc_type', sa.String(length=20), nullable=True),
    sa.Column('verification_doc_number', sa.String(length=40), nullable=True),
    sa.Column('verification_document_key', sa.String(length=200), nullable=True),
    sa.Column('verification_note', sa.String(length=500), nullable=True),
    sa.Column('verification_submitted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('platform_fee_bps', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("slug NOT IN ('admin', 'api', 'archive', 'dashboard', 'listings', 'login', 'new', 'onboarding', 'payouts', 'scan', 'settings', 'team', 'venue')", name=op.f('ck_hosts_slug_not_reserved')),
    sa.CheckConstraint('lat IS NULL OR lat BETWEEN -90 AND 90', name=op.f('ck_hosts_lat_range')),
    sa.CheckConstraint('lng IS NULL OR lng BETWEEN -180 AND 180', name=op.f('ck_hosts_lng_range')),
    sa.CheckConstraint('platform_fee_bps BETWEEN 0 AND 5000', name=op.f('ck_hosts_fee_range')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_hosts')),
    sa.UniqueConstraint('slug', name=op.f('uq_hosts_slug'))
    )
    op.create_table('users',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('phone', sa.String(length=20), nullable=True),
    sa.Column('email', sa.String(length=254), nullable=True),
    sa.Column('name', sa.String(length=120), nullable=True),
    sa.Column('role', sa.Enum('attendee', 'admin', name='role', native_enum=False, create_constraint=True, length=24), nullable=False),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.Column('default_location', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=True),
    sa.Column('notification_prefs', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint('deleted_at IS NOT NULL OR phone IS NOT NULL OR email IS NOT NULL', name=op.f('ck_users_has_contact')),
    sa.CheckConstraint('email IS NULL OR email = lower(email)', name=op.f('ck_users_email_lowercase')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_users')),
    sa.UniqueConstraint('email', name=op.f('uq_users_email')),
    sa.UniqueConstraint('phone', name=op.f('uq_users_phone'))
    )
    op.create_table('audit_log',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('actor_user_id', sa.Uuid(), nullable=True),
    sa.Column('action', sa.String(length=60), nullable=False),
    sa.Column('entity_type', sa.String(length=40), nullable=False),
    sa.Column('entity_id', sa.String(length=64), nullable=True),
    sa.Column('data', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['actor_user_id'], ['users.id'], name=op.f('fk_audit_log_actor_user_id_users'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_audit_log'))
    )
    op.create_index(op.f('ix_audit_log_actor_user_id'), 'audit_log', ['actor_user_id'], unique=False)
    op.create_index('ix_audit_log_entity', 'audit_log', ['entity_type', 'entity_id'], unique=False)
    op.create_table('host_members',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('host_id', sa.Uuid(), nullable=False),
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('role', sa.Enum('owner', 'staff', name='role', native_enum=False, create_constraint=True, length=24), nullable=False),
    sa.Column('invited_by', sa.Uuid(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['host_id'], ['hosts.id'], name=op.f('fk_host_members_host_id_hosts'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['invited_by'], ['users.id'], name=op.f('fk_host_members_invited_by_users'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_host_members_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_host_members')),
    sa.UniqueConstraint('host_id', 'user_id', name='uq_host_members_host_user')
    )
    op.create_index(op.f('ix_host_members_user_id'), 'host_members', ['user_id'], unique=False)
    op.create_table('listings',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('host_id', sa.Uuid(), nullable=False),
    sa.Column('title', sa.String(length=160), nullable=False),
    sa.Column('slug', sa.String(length=180), nullable=False),
    sa.Column('category', sa.Enum('events', 'activities', 'fitness', 'shows', 'bites', name='category', native_enum=False, create_constraint=True, length=24), nullable=False),
    sa.Column('subtype', sa.String(length=40), nullable=True),
    sa.Column('kind', sa.Enum('one_time', 'always_on', name='kind', native_enum=False, create_constraint=True, length=24), nullable=False),
    sa.Column('status', sa.Enum('draft', 'in_review', 'published', 'paused', 'ended', 'cancelled', 'rejected', 'deleted', name='status', native_enum=False, create_constraint=True, length=24), nullable=False),
    sa.Column('description', sa.Text(), nullable=True),
    sa.Column('cover_image_url', sa.String(length=500), nullable=True),
    sa.Column('venue_name', sa.String(length=160), nullable=True),
    sa.Column('address', sa.String(length=300), nullable=True),
    sa.Column('area', sa.String(length=120), nullable=True),
    sa.Column('lat', sa.Float(), nullable=True),
    sa.Column('lng', sa.Float(), nullable=True),
    sa.Column('is_online', sa.Boolean(), nullable=False),
    sa.Column('online_url', sa.String(length=500), nullable=True),
    sa.Column('starts_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('ends_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('registration_deadline', sa.DateTime(timezone=True), nullable=True),
    sa.Column('schedule', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=True),
    sa.Column('attributes', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=False),
    sa.Column('whats_included', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=False),
    sa.Column('rules', sa.Text(), nullable=True),
    sa.Column('age_min', sa.Integer(), nullable=True),
    sa.Column('min_price_npr', sa.Integer(), nullable=True),
    sa.Column('is_free', sa.Boolean(), nullable=False),
    sa.Column('rejection_reason', sa.String(length=500), nullable=True),
    sa.Column('submitted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('published_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('ended_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('cancelled_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint('age_min IS NULL OR age_min >= 0', name=op.f('ck_listings_age_min_nonneg')),
    sa.CheckConstraint('lat IS NULL OR lat BETWEEN -90 AND 90', name=op.f('ck_listings_lat_range')),
    sa.CheckConstraint('lng IS NULL OR lng BETWEEN -180 AND 180', name=op.f('ck_listings_lng_range')),
    sa.CheckConstraint('min_price_npr IS NULL OR min_price_npr >= 0', name=op.f('ck_listings_min_price_nonneg')),
    sa.CheckConstraint('starts_at IS NULL OR ends_at IS NULL OR ends_at > starts_at', name=op.f('ck_listings_time_order')),
    sa.ForeignKeyConstraint(['host_id'], ['hosts.id'], name=op.f('fk_listings_host_id_hosts')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_listings')),
    sa.UniqueConstraint('slug', name=op.f('uq_listings_slug'))
    )
    op.create_index('ix_listings_host_status', 'listings', ['host_id', 'status'], unique=False)
    op.create_index('ix_listings_published_category_starts_at', 'listings', ['category', 'starts_at'], unique=False, postgresql_where=sa.text("status = 'published'"), sqlite_where=sa.text("status = 'published'"))
    op.create_index('ix_listings_published_lat_lng', 'listings', ['lat', 'lng'], unique=False, postgresql_where=sa.text("status = 'published'"), sqlite_where=sa.text("status = 'published'"))
    op.create_index('ix_listings_status_kind_ends_at', 'listings', ['status', 'kind', 'ends_at'], unique=False)
    op.create_table('payout_requests',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('host_id', sa.Uuid(), nullable=False),
    sa.Column('amount_npr', sa.BigInteger(), nullable=False),
    sa.Column('status', sa.Enum('requested', 'approved', 'rejected', 'paid', name='status', native_enum=False, create_constraint=True, length=24), nullable=False),
    sa.Column('method', sa.Enum('bank', 'khalti', 'esewa', name='method', native_enum=False, create_constraint=True, length=24), nullable=False),
    sa.Column('account_details', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=False),
    sa.Column('note', sa.String(length=500), nullable=True),
    sa.Column('requested_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('processed_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint('amount_npr > 0', name=op.f('ck_payout_requests_amount_positive')),
    sa.ForeignKeyConstraint(['host_id'], ['hosts.id'], name=op.f('fk_payout_requests_host_id_hosts')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_payout_requests'))
    )
    op.create_index('ix_payout_requests_host_status', 'payout_requests', ['host_id', 'status'], unique=False)
    op.create_index('ix_payout_requests_status_requested_at', 'payout_requests', ['status', 'requested_at'], unique=False)
    op.create_table('listing_images',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('listing_id', sa.Uuid(), nullable=False),
    sa.Column('url', sa.String(length=500), nullable=False),
    sa.Column('position', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['listing_id'], ['listings.id'], name=op.f('fk_listing_images_listing_id_listings'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_listing_images'))
    )
    op.create_index(op.f('ix_listing_images_listing_id'), 'listing_images', ['listing_id'], unique=False)
    op.create_table('payouts',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('host_id', sa.Uuid(), nullable=False),
    sa.Column('payout_request_id', sa.Uuid(), nullable=False),
    sa.Column('amount_npr', sa.BigInteger(), nullable=False),
    sa.Column('reference', sa.String(length=120), nullable=True),
    sa.Column('paid_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint('amount_npr > 0', name=op.f('ck_payouts_amount_positive')),
    sa.ForeignKeyConstraint(['host_id'], ['hosts.id'], name=op.f('fk_payouts_host_id_hosts')),
    sa.ForeignKeyConstraint(['payout_request_id'], ['payout_requests.id'], name=op.f('fk_payouts_payout_request_id_payout_requests')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_payouts')),
    sa.UniqueConstraint('payout_request_id', name=op.f('uq_payouts_payout_request_id'))
    )
    op.create_index(op.f('ix_payouts_host_id'), 'payouts', ['host_id'], unique=False)
    op.create_table('reports',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('listing_id', sa.Uuid(), nullable=False),
    sa.Column('reporter_user_id', sa.Uuid(), nullable=False),
    sa.Column('reason', sa.String(length=60), nullable=False),
    sa.Column('details', sa.String(length=1000), nullable=True),
    sa.Column('status', sa.Enum('open', 'resolved', 'dismissed', name='status', native_enum=False, create_constraint=True, length=24), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('resolved_by', sa.Uuid(), nullable=True),
    sa.Column('resolved_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['listing_id'], ['listings.id'], name=op.f('fk_reports_listing_id_listings')),
    sa.ForeignKeyConstraint(['reporter_user_id'], ['users.id'], name=op.f('fk_reports_reporter_user_id_users')),
    sa.ForeignKeyConstraint(['resolved_by'], ['users.id'], name=op.f('fk_reports_resolved_by_users'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_reports'))
    )
    op.create_index(op.f('ix_reports_listing_id'), 'reports', ['listing_id'], unique=False)
    op.create_index('ix_reports_status_created_at', 'reports', ['status', 'created_at'], unique=False)
    op.create_table('saved_items',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('listing_id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['listing_id'], ['listings.id'], name=op.f('fk_saved_items_listing_id_listings'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_saved_items_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_saved_items')),
    sa.UniqueConstraint('user_id', 'listing_id', name='uq_saved_items_user_listing')
    )
    op.create_table('slots',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('listing_id', sa.Uuid(), nullable=False),
    sa.Column('starts_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('ends_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('status', sa.Enum('open', 'closed', name='status', native_enum=False, create_constraint=True, length=24), nullable=False),
    sa.CheckConstraint('ends_at > starts_at', name=op.f('ck_slots_time_order')),
    sa.ForeignKeyConstraint(['listing_id'], ['listings.id'], name=op.f('fk_slots_listing_id_listings'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_slots')),
    sa.UniqueConstraint('listing_id', 'starts_at', name='uq_slots_listing_starts_at')
    )
    op.create_index('ix_slots_starts_at', 'slots', ['starts_at'], unique=False)
    op.create_table('ticket_types',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('listing_id', sa.Uuid(), nullable=False),
    sa.Column('name', sa.String(length=80), nullable=False),
    sa.Column('description', sa.String(length=500), nullable=True),
    sa.Column('price_npr', sa.Integer(), nullable=False),
    sa.Column('capacity', sa.Integer(), nullable=False),
    sa.Column('max_per_user', sa.Integer(), nullable=False),
    sa.Column('admits', sa.Integer(), nullable=False),
    sa.Column('kind', sa.Enum('standard', 'vip', 'group', 'table', 'drop_in', 'pack', name='kind', native_enum=False, create_constraint=True, length=24), nullable=False),
    sa.Column('party_min', sa.Integer(), nullable=True),
    sa.Column('party_max', sa.Integer(), nullable=True),
    sa.Column('sales_start', sa.DateTime(timezone=True), nullable=True),
    sa.Column('sales_end', sa.DateTime(timezone=True), nullable=True),
    sa.Column('position', sa.Integer(), nullable=False),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.CheckConstraint('(party_min IS NULL OR party_min > 0) AND (party_max IS NULL OR party_max > 0) AND (party_min IS NULL OR party_max IS NULL OR party_max >= party_min)', name=op.f('ck_ticket_types_party_range')),
    sa.CheckConstraint('admits > 0', name=op.f('ck_ticket_types_admits_positive')),
    sa.CheckConstraint('capacity > 0', name=op.f('ck_ticket_types_capacity_positive')),
    sa.CheckConstraint('max_per_user > 0', name=op.f('ck_ticket_types_max_per_user_positive')),
    sa.CheckConstraint('price_npr >= 0', name=op.f('ck_ticket_types_price_nonneg')),
    sa.ForeignKeyConstraint(['listing_id'], ['listings.id'], name=op.f('fk_ticket_types_listing_id_listings'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_ticket_types'))
    )
    op.create_index(op.f('ix_ticket_types_listing_id'), 'ticket_types', ['listing_id'], unique=False)
    op.create_table('bookings',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('listing_id', sa.Uuid(), nullable=False),
    sa.Column('slot_id', sa.Uuid(), nullable=False),
    sa.Column('status', sa.Enum('pending', 'confirmed', 'cancelled', 'expired', name='status', native_enum=False, create_constraint=True, length=24), nullable=False),
    sa.Column('total_npr', sa.Integer(), nullable=False),
    sa.Column('platform_fee_npr', sa.Integer(), nullable=False),
    sa.Column('party_size', sa.Integer(), nullable=True),
    sa.Column('idempotency_key', sa.String(length=80), nullable=True),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('confirmed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('cancelled_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('cancelled_by', sa.Enum('user', 'host', 'admin', 'system', name='cancelled_by', native_enum=False, create_constraint=True, length=24), nullable=True),
    sa.Column('cancel_reason', sa.String(length=500), nullable=True),
    sa.Column('reminded_24h_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('reminded_2h_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('settled_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint('party_size IS NULL OR party_size > 0', name=op.f('ck_bookings_party_size_positive')),
    sa.CheckConstraint('platform_fee_npr >= 0 AND platform_fee_npr <= total_npr', name=op.f('ck_bookings_fee_within_total')),
    sa.CheckConstraint('total_npr >= 0', name=op.f('ck_bookings_total_nonneg')),
    sa.ForeignKeyConstraint(['listing_id'], ['listings.id'], name=op.f('fk_bookings_listing_id_listings')),
    sa.ForeignKeyConstraint(['slot_id'], ['slots.id'], name=op.f('fk_bookings_slot_id_slots')),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_bookings_user_id_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_bookings')),
    sa.UniqueConstraint('user_id', 'idempotency_key', name='uq_bookings_user_idempotency_key')
    )
    op.create_index('ix_bookings_listing_status', 'bookings', ['listing_id', 'status'], unique=False)
    op.create_index('ix_bookings_pending_expires_at', 'bookings', ['expires_at'], unique=False, postgresql_where=sa.text("status = 'pending'"), sqlite_where=sa.text("status = 'pending'"))
    op.create_index('ix_bookings_slot_status', 'bookings', ['slot_id', 'status'], unique=False)
    op.create_index('ix_bookings_user_created_at', 'bookings', ['user_id', 'created_at'], unique=False)
    op.create_table('slot_inventory',
    sa.Column('slot_id', sa.Uuid(), nullable=False),
    sa.Column('ticket_type_id', sa.Uuid(), nullable=False),
    sa.Column('sold', sa.Integer(), nullable=False),
    sa.CheckConstraint('sold >= 0', name=op.f('ck_slot_inventory_sold_nonneg')),
    sa.ForeignKeyConstraint(['slot_id'], ['slots.id'], name=op.f('fk_slot_inventory_slot_id_slots'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['ticket_type_id'], ['ticket_types.id'], name=op.f('fk_slot_inventory_ticket_type_id_ticket_types'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('slot_id', 'ticket_type_id', name=op.f('pk_slot_inventory'))
    )
    op.create_index(op.f('ix_slot_inventory_ticket_type_id'), 'slot_inventory', ['ticket_type_id'], unique=False)
    op.create_table('payments',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('booking_id', sa.Uuid(), nullable=False),
    sa.Column('provider', sa.Enum('khalti', 'esewa', 'mock', name='provider', native_enum=False, create_constraint=True, length=24), nullable=False),
    sa.Column('status', sa.Enum('initiated', 'completed', 'failed', 'refunded', name='status', native_enum=False, create_constraint=True, length=24), nullable=False),
    sa.Column('amount_npr', sa.Integer(), nullable=False),
    sa.Column('provider_ref', sa.String(length=120), nullable=False),
    sa.Column('provider_txn_id', sa.String(length=120), nullable=True),
    sa.Column('raw', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=True),
    sa.Column('idempotency_key', sa.String(length=80), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint('amount_npr > 0', name=op.f('ck_payments_amount_positive')),
    sa.ForeignKeyConstraint(['booking_id'], ['bookings.id'], name=op.f('fk_payments_booking_id_bookings')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_payments')),
    sa.UniqueConstraint('booking_id', 'idempotency_key', name='uq_payments_booking_idempotency_key'),
    sa.UniqueConstraint('provider_ref', name=op.f('uq_payments_provider_ref'))
    )
    op.create_index(op.f('ix_payments_booking_id'), 'payments', ['booking_id'], unique=False)
    op.create_index('ix_payments_status_created_at', 'payments', ['status', 'created_at'], unique=False)
    op.create_table('tickets',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('booking_id', sa.Uuid(), nullable=False),
    sa.Column('listing_id', sa.Uuid(), nullable=False),
    sa.Column('slot_id', sa.Uuid(), nullable=False),
    sa.Column('ticket_type_id', sa.Uuid(), nullable=False),
    sa.Column('status', sa.Enum('pending', 'valid', 'checked_in', 'cancelled', name='status', native_enum=False, create_constraint=True, length=24), nullable=False),
    sa.Column('token_hash', sa.String(length=64), nullable=False),
    sa.Column('token_nonce', sa.String(length=32), nullable=False),
    sa.Column('admits', sa.Integer(), nullable=False),
    sa.Column('unit_price_npr', sa.Integer(), nullable=False),
    sa.Column('checked_in_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('checked_in_by', sa.Uuid(), nullable=True),
    sa.CheckConstraint('admits > 0', name=op.f('ck_tickets_admits_positive')),
    sa.CheckConstraint('unit_price_npr >= 0', name=op.f('ck_tickets_unit_price_nonneg')),
    sa.ForeignKeyConstraint(['booking_id'], ['bookings.id'], name=op.f('fk_tickets_booking_id_bookings'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['checked_in_by'], ['users.id'], name=op.f('fk_tickets_checked_in_by_users'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['listing_id'], ['listings.id'], name=op.f('fk_tickets_listing_id_listings')),
    sa.ForeignKeyConstraint(['slot_id'], ['slots.id'], name=op.f('fk_tickets_slot_id_slots')),
    sa.ForeignKeyConstraint(['ticket_type_id'], ['ticket_types.id'], name=op.f('fk_tickets_ticket_type_id_ticket_types')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_tickets')),
    sa.UniqueConstraint('token_hash', name=op.f('uq_tickets_token_hash'))
    )
    op.create_index(op.f('ix_tickets_booking_id'), 'tickets', ['booking_id'], unique=False)
    op.create_index('ix_tickets_listing_status', 'tickets', ['listing_id', 'status'], unique=False)
    op.create_index('ix_tickets_slot_status', 'tickets', ['slot_id', 'status'], unique=False)
    op.create_table('refunds',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('booking_id', sa.Uuid(), nullable=False),
    sa.Column('payment_id', sa.Uuid(), nullable=False),
    sa.Column('amount_npr', sa.Integer(), nullable=False),
    sa.Column('status', sa.Enum('pending', 'processed', 'failed', name='status', native_enum=False, create_constraint=True, length=24), nullable=False),
    sa.Column('reason', sa.Enum('attendee_cancelled', 'listing_cancelled', 'host_cancelled', 'admin', 'late_payment', name='reason', native_enum=False, create_constraint=True, length=24), nullable=False),
    sa.Column('provider_ref', sa.String(length=120), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('processed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('processed_by', sa.Uuid(), nullable=True),
    sa.CheckConstraint('amount_npr > 0', name=op.f('ck_refunds_amount_positive')),
    sa.ForeignKeyConstraint(['booking_id'], ['bookings.id'], name=op.f('fk_refunds_booking_id_bookings')),
    sa.ForeignKeyConstraint(['payment_id'], ['payments.id'], name=op.f('fk_refunds_payment_id_payments')),
    sa.ForeignKeyConstraint(['processed_by'], ['users.id'], name=op.f('fk_refunds_processed_by_users'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_refunds'))
    )
    op.create_index(op.f('ix_refunds_booking_id'), 'refunds', ['booking_id'], unique=False)
    op.create_index(op.f('ix_refunds_payment_id'), 'refunds', ['payment_id'], unique=False)
    op.create_index('ix_refunds_status_created_at', 'refunds', ['status', 'created_at'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_refunds_status_created_at', table_name='refunds')
    op.drop_index(op.f('ix_refunds_payment_id'), table_name='refunds')
    op.drop_index(op.f('ix_refunds_booking_id'), table_name='refunds')
    op.drop_table('refunds')
    op.drop_index('ix_tickets_slot_status', table_name='tickets')
    op.drop_index('ix_tickets_listing_status', table_name='tickets')
    op.drop_index(op.f('ix_tickets_booking_id'), table_name='tickets')
    op.drop_table('tickets')
    op.drop_index('ix_payments_status_created_at', table_name='payments')
    op.drop_index(op.f('ix_payments_booking_id'), table_name='payments')
    op.drop_table('payments')
    op.drop_index(op.f('ix_slot_inventory_ticket_type_id'), table_name='slot_inventory')
    op.drop_table('slot_inventory')
    op.drop_index('ix_bookings_user_created_at', table_name='bookings')
    op.drop_index('ix_bookings_slot_status', table_name='bookings')
    op.drop_index('ix_bookings_pending_expires_at', table_name='bookings', postgresql_where=sa.text("status = 'pending'"), sqlite_where=sa.text("status = 'pending'"))
    op.drop_index('ix_bookings_listing_status', table_name='bookings')
    op.drop_table('bookings')
    op.drop_index(op.f('ix_ticket_types_listing_id'), table_name='ticket_types')
    op.drop_table('ticket_types')
    op.drop_index('ix_slots_starts_at', table_name='slots')
    op.drop_table('slots')
    op.drop_table('saved_items')
    op.drop_index('ix_reports_status_created_at', table_name='reports')
    op.drop_index(op.f('ix_reports_listing_id'), table_name='reports')
    op.drop_table('reports')
    op.drop_index(op.f('ix_payouts_host_id'), table_name='payouts')
    op.drop_table('payouts')
    op.drop_index(op.f('ix_listing_images_listing_id'), table_name='listing_images')
    op.drop_table('listing_images')
    op.drop_index('ix_payout_requests_status_requested_at', table_name='payout_requests')
    op.drop_index('ix_payout_requests_host_status', table_name='payout_requests')
    op.drop_table('payout_requests')
    op.drop_index('ix_listings_status_kind_ends_at', table_name='listings')
    op.drop_index('ix_listings_published_lat_lng', table_name='listings', postgresql_where=sa.text("status = 'published'"), sqlite_where=sa.text("status = 'published'"))
    op.drop_index('ix_listings_published_category_starts_at', table_name='listings', postgresql_where=sa.text("status = 'published'"), sqlite_where=sa.text("status = 'published'"))
    op.drop_index('ix_listings_host_status', table_name='listings')
    op.drop_table('listings')
    op.drop_index(op.f('ix_host_members_user_id'), table_name='host_members')
    op.drop_table('host_members')
    op.drop_index('ix_audit_log_entity', table_name='audit_log')
    op.drop_index(op.f('ix_audit_log_actor_user_id'), table_name='audit_log')
    op.drop_table('audit_log')
    op.drop_table('users')
    op.drop_table('hosts')
