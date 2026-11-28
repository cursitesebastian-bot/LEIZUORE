// JSDoc typedefs for the ZOURE API (docs/api-contract.md). No runtime code.
// Use them in editors with: /** @type {import("@/lib/api/types").ListingCard} */

/**
 * @typedef {"events"|"activities"|"fitness"|"shows"|"bites"} Category
 * @typedef {"one_time"|"always_on"} ListingKind
 * @typedef {"draft"|"in_review"|"published"|"paused"|"ended"|"cancelled"|"rejected"|"deleted"} ListingStatus
 * @typedef {"phone"|"email"} Channel
 */

/**
 * Cursor pagination: pass `next_cursor` back as `cursor`.
 * @template T
 * @typedef {{ items: T[], next_cursor: string|null }} Page
 */

/**
 * @typedef {Object} HostCard
 * @property {string} id
 * @property {string} name
 * @property {string} slug
 * @property {"organizer"|"venue"|"restaurant"|"gym_studio"|"individual"} type
 * @property {string|null} logo_url
 * @property {string|null} bio
 * @property {boolean} is_verified
 */

/**
 * @typedef {Object} ListingCard   Lists, rails and grids (every card in the app is built from this).
 * @property {string} id
 * @property {string} slug                    Link to `/${category}/${slug}`
 * @property {Category} category
 * @property {string} subtype
 * @property {ListingKind} kind
 * @property {string} title
 * @property {string|null} cover_image_url
 * @property {string|null} venue_name
 * @property {string|null} area
 * @property {boolean} is_online
 * @property {string|null} starts_at          one_time only (ISO, UTC)
 * @property {string|null} ends_at            one_time only
 * @property {{label: string, open_now: boolean, hours_today: string|null}|null} schedule_summary   always_on only
 * @property {string|null} next_slot_at
 * @property {number|null} price_from_npr
 * @property {boolean} is_free
 * @property {number|null} distance_km        null when no lat/lng was sent
 * @property {number} going
 * @property {"Intimate"|"Medium"|"Large"|"Huge"|null} size_label   one_time only
 * @property {string|null} popularity_label   always_on only, e.g. "42 booked this week"
 * @property {"available"|"few_left"|"sold_out"|null} availability  one_time only
 * @property {{difficulty?: string, cuisines?: string[], price_range?: number, level?: string, language?: string, genre?: string, offers?: string[]}} highlights
 * @property {HostCard} host
 * @property {number|null} rating             only shown when non-null (no review system yet)
 */

/**
 * @typedef {Object} TicketType
 * @property {string} id
 * @property {string} name
 * @property {string|null} description
 * @property {number} price_npr
 * @property {number} admits
 * @property {"standard"|"vip"|"group"|"table"|"drop_in"|"pack"} kind
 * @property {number} max_per_user
 * @property {number|null} party_min
 * @property {number|null} party_max
 * @property {string|null} sales_start
 * @property {string|null} sales_end
 * @property {"on_sale"|"not_started"|"ended"} sale_status
 */

/**
 * @typedef {ListingCard & {
 *   description: string|null, images: {url: string, position: number}[], address: string|null,
 *   lat: number|null, lng: number|null, attributes: Record<string, unknown>, whats_included: string[],
 *   rules: string|null, age_min: number|null, schedule: object|null, registration_deadline: string|null,
 *   ticket_types: TicketType[], booking_status: "open"|"sold_out"|"closed"|"ended",
 *   primary_slot_id: string|null, cancellation_policy: {refund_window_hours: number, text: string},
 *   host: HostCard & {social_links: object|null, phone: string|null, address: string|null, lat: number|null, lng: number|null}
 * }} ListingDetail
 */

/**
 * @typedef {Object} Slot
 * @property {string} id
 * @property {string} starts_at
 * @property {string} ends_at
 * @property {"open"|"closed"|"sold_out"|"past"} status
 * @property {{ticket_type_id: string, remaining: number, on_sale: boolean}[]} tickets
 */

/**
 * @typedef {Object} ListScope
 * @property {"nearby"|"all"} mode
 * @property {number} [lat]
 * @property {number} [lng]
 * @property {number} [radius_km]
 * @property {number} total
 */

/** @typedef {Page<ListingCard> & {scope: ListScope}} ListingPage */

/** @typedef {{label: string, area: string, district: string, lat: number, lng: number}} Area */

/**
 * @typedef {Object} Membership
 * @property {string} host_id
 * @property {string} host_name
 * @property {string} host_slug
 * @property {"owner"|"staff"} role
 * @property {"none"|"pending"|"verified"|"rejected"} verification_status
 * @property {string|null} logo_url
 */

/**
 * @typedef {Object} Me
 * @property {string} id
 * @property {string|null} phone
 * @property {string|null} email
 * @property {string|null} name
 * @property {"attendee"|"admin"} role
 * @property {{label: string, lat: number, lng: number}|null} default_location
 * @property {{booking_updates: boolean, reminders: boolean, marketing: boolean}} notification_prefs
 * @property {Membership[]} memberships
 */

/** @typedef {{access_token: string, refresh_token: string, token_type: string, expires_in: number, user: Me}} AuthResponse */

/**
 * @typedef {Object} BookingTicket
 * @property {string} id
 * @property {string} ticket_type_id
 * @property {string} ticket_type_name
 * @property {"pending"|"valid"|"checked_in"|"cancelled"} status
 * @property {number} admits
 * @property {number} unit_price_npr
 * @property {string} [qr_token]          only when valid or checked_in
 * @property {string} short_code
 * @property {string|null} checked_in_at
 */

/**
 * @typedef {Object} Booking
 * @property {string} id
 * @property {"pending"|"confirmed"|"cancelled"|"expired"} status
 * @property {number} total_npr
 * @property {string|null} expires_at
 * @property {string|null} confirmed_at
 * @property {string|null} cancelled_at
 * @property {"user"|"host"|"admin"|"system"|null} cancelled_by
 * @property {number|null} party_size
 * @property {{id: string, slug: string, title: string, category: Category, cover_image_url: string|null, venue_name: string|null, address: string|null, lat: number|null, lng: number|null, is_online: boolean, online_url?: string}} listing
 * @property {{id: string, starts_at: string, ends_at: string}} slot
 * @property {BookingTicket[]} tickets
 * @property {{provider: "khalti"|"esewa"|"mock", status: string}|null} payment
 * @property {{status: "pending"|"processed", amount_npr: number}|null} refund
 * @property {boolean} can_cancel
 * @property {number} refund_if_cancelled_npr
 * @property {string} created_at
 */

/**
 * @typedef {Object} PaymentInitiation
 * @property {string} payment_id
 * @property {"khalti"|"esewa"|"mock"} provider
 * @property {number} amount_npr
 * @property {string} expires_at
 * @property {{type: "redirect", url: string}|{type: "form_post", url: string, fields: Record<string, string>}} action
 */

/**
 * @typedef {Object} HostListingRow
 * @property {string} id
 * @property {string} slug
 * @property {string} title
 * @property {Category} category
 * @property {string} subtype
 * @property {ListingKind} kind
 * @property {ListingStatus} status
 * @property {string|null} rejection_reason
 * @property {string|null} cover_image_url
 * @property {string|null} starts_at
 * @property {string|null} ends_at
 * @property {string|null} next_slot_at
 * @property {number} tickets_sold
 * @property {number} capacity_total
 * @property {number} revenue_npr
 * @property {string} created_at
 * @property {string} updated_at
 * @property {{edit: boolean, publish: boolean, pause: boolean, resume: boolean, duplicate: boolean, cancel: boolean, delete: boolean}} can
 */

/** @typedef {HostListingRow & Record<string, unknown>} HostListing  Row plus every editable field (see the write body in the contract). */

/**
 * @typedef {Object} HostPrivate
 * @property {string} id
 * @property {string} name
 * @property {string} slug
 * @property {"none"|"pending"|"verified"|"rejected"} verification_status
 * @property {string|null} verification_note
 * @property {number} platform_fee_bps
 * @property {"owner"|"staff"} role
 * @property {boolean} can_sell_paid
 * @property {boolean} review_required
 */

/**
 * @typedef {Object} HostDashboard
 * @property {number} upcoming_listings
 * @property {number} live_listings
 * @property {number} in_review
 * @property {number} tickets_sold
 * @property {number} gross_npr
 * @property {number} fee_npr
 * @property {number} net_npr
 * @property {number} today_bookings
 * @property {number} checked_in_today
 * @property {{id: string, title: string, starts_at: string}|null} next_listing
 */

/**
 * @typedef {Object} ScanResult
 * @property {"valid"|"already_used"|"wrong_event"|"cancelled"|"not_found"|"not_today"} result
 * @property {string} message
 * @property {string} [attendee_name]
 * @property {string} [ticket_type]
 * @property {number} [admits]
 * @property {string|null} [checked_in_at]
 * @property {{checked_in: number, total: number}} counters
 */

/**
 * @typedef {Object} PayoutRequest
 * @property {string} id
 * @property {number} amount_npr
 * @property {"requested"|"approved"|"rejected"|"paid"} status
 * @property {"bank"|"khalti"|"esewa"} method
 * @property {string|null} note
 * @property {string} requested_at
 * @property {string|null} processed_at
 */

/**
 * @typedef {Object} AdminOverview
 * @property {number} in_review
 * @property {number} pending_verifications
 * @property {number} open_reports
 * @property {number} pending_refunds
 * @property {number} pending_payouts
 */

export {};
