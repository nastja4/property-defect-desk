-- All business rules are here and nowhere else. Python and templates only read the results.

DROP VIEW IF EXISTS worklist;
DROP VIEW IF EXISTS portfolio_total;
DROP VIEW IF EXISTS property_summary;
DROP VIEW IF EXISTS unit_overview;
DROP VIEW IF EXISTS current_base_rent;
DROP VIEW IF EXISTS current_lease;
DROP VIEW IF EXISTS current_unit;

-- A unit counts from the day it becomes available.
CREATE VIEW current_unit AS
SELECT u.*
FROM unit u, setting s
WHERE u.available_from <= s.reference_date;

-- A lease counts if it is running on the reference date and confirmed.
-- Any state other than 'active', known or unknown, does not count.
CREATE VIEW current_lease AS
SELECT l.*
FROM lease l, setting s
WHERE l.starts_on <= s.reference_date
  AND (l.ends_on IS NULL OR l.ends_on >= s.reference_date)
  AND l.state = 'active';

-- Monthly base rent per unit: approved base rent items of a current lease.
-- Service charges and heating are not part of it.
CREATE VIEW current_base_rent AS
SELECT l.unit_id, ROUND(SUM(r.amount_eur), 2) AS base_rent
FROM current_lease l
JOIN rent_item r ON r.lease_id = l.lease_id
JOIN setting s
WHERE r.kind = 'base_rent'
  AND r.state = 'approved'
  AND r.valid_from <= s.reference_date
  AND (r.valid_to IS NULL OR r.valid_to >= s.reference_date)
GROUP BY l.unit_id;

-- One row per existing unit. A unit is let if it has a current lease, otherwise vacant.
CREATE VIEW unit_overview AS
SELECT u.unit_id, u.owner_code, u.property_no, u.unit_no, u.unit_type, u.floor_area_m2,
       EXISTS (SELECT 1 FROM current_lease l WHERE l.unit_id = u.unit_id) AS is_let,
       r.base_rent
FROM current_unit u
LEFT JOIN current_base_rent r ON r.unit_id = u.unit_id;

-- Figures per property. The key is always owner_code + property_no.
CREATE VIEW property_summary AS
SELECT p.owner_code, p.property_no, p.name, p.city,
       COUNT(u.unit_id)                               AS units,
       COALESCE(SUM(u.is_let), 0)                     AS let_units,
       COUNT(u.unit_id) - COALESCE(SUM(u.is_let), 0)  AS vacant_units,
       ROUND(COALESCE(SUM(u.base_rent), 0), 2)        AS base_rent_total
FROM property p
LEFT JOIN unit_overview u ON u.owner_code = p.owner_code AND u.property_no = p.property_no
GROUP BY p.owner_code, p.property_no, p.name, p.city;

CREATE VIEW portfolio_total AS
SELECT COUNT(*)                                AS properties,
       COALESCE(SUM(units), 0)                 AS units,
       COALESCE(SUM(let_units), 0)             AS let_units,
       COALESCE(SUM(vacant_units), 0)          AS vacant_units,
       ROUND(COALESCE(SUM(base_rent_total), 0), 2) AS base_rent_total
FROM property_summary;

-- Worklist of the property managers.
--   proposed_*:  what the app suggests. The AI suggestion, except that a safety keyword
--                always makes it an emergency.
--   trade, urgency (from report): the current value, at first equal to the proposal.
--   urgency_level: urgency, or 'unsorted' if there is none yet
--   sort_rank:   emergencies first, then unsorted reports, because they could be one
--   decision:    pending | accepted | corrected | set manually (there was no AI suggestion)
CREATE VIEW worklist AS
SELECT x.*,
       (x.ai_status = 'ok' AND x.trade   IS NOT x.proposed_trade)   AS trade_changed,
       (x.proposed_urgency IS NOT NULL AND x.urgency IS NOT x.proposed_urgency) AS urgency_changed,
       CASE
           WHEN x.decided_at IS NULL  THEN 'pending'
           WHEN x.ai_status <> 'ok'   THEN 'set manually'
           WHEN x.trade = x.proposed_trade AND x.urgency = x.proposed_urgency THEN 'accepted'
           ELSE 'corrected'
       END AS decision
FROM (
    SELECT r.*, p.name AS property_name, p.city,
           r.ai_trade AS proposed_trade,
           CASE WHEN r.safety_keyword IS NOT NULL THEN 'emergency' ELSE r.ai_urgency END
               AS proposed_urgency,
           COALESCE(r.urgency, 'unsorted') AS urgency_level,
           CASE r.urgency WHEN 'emergency' THEN 1 WHEN 'urgent' THEN 3 WHEN 'routine' THEN 4
                          ELSE 2 END AS sort_rank
    FROM report r
    -- LEFT JOIN: a report stays visible even if its property disappears from the portfolio.
    LEFT JOIN property p ON p.owner_code = r.owner_code AND p.property_no = r.property_no
) x;
