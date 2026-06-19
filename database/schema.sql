-- schema.sql
--
-- Table definitions for the daystar database. Database-agnostic: tables are
-- created in whatever database the connection selects (daystar.core.database
-- connects to settings.MARIADB_DATABASE). The database itself is provisioned
-- out of band — docker compose for dev, the service container for CI tests.

CREATE TABLE IF NOT EXISTS sleeps (
    id INT AUTO_INCREMENT PRIMARY KEY,

    -- Circadian day anchor
    day DATE NOT NULL,

    -- Canonical timestamps
    start_ts DATETIME NOT NULL,
    end_ts   DATETIME NOT NULL,

    -- Domain fields
    in_bed_duration INT NULL,
    sleep_duration  INT NULL,
    light_duration  INT NULL,
    deep_duration   INT NULL,
    rem_duration    INT NULL,
    awake_duration  INT NULL,

    efficiency INT NULL,
    avg_hr     INT NULL,
    avg_hrv    INT NULL,
    lowest_hr  INT NULL,

    period_id VARCHAR(64) NOT NULL,
    restless_periods INT NULL,
    session_type VARCHAR(32) NULL,

    oura_sleep_id VARCHAR(64) NULL,
    source VARCHAR(32) DEFAULT 'oura',

    hr_array     JSON NULL,
    hrv_array    JSON NULL,
    -- Sleep stages + motion: per-epoch {interval, items, timestamp} series
    -- (see assembler/fetch_oura.py:build_phase_series), not raw digit strings.
    motion_array JSON NULL,
    hypnogram    JSON NULL,

    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,

    UNIQUE KEY unique_sleep (day, period_id),
    UNIQUE KEY unique_oura_sleep_id (oura_sleep_id),

    INDEX idx_start_ts (start_ts),
    INDEX idx_session_type (session_type)
);

CREATE TABLE IF NOT EXISTS sessions (
    id INT AUTO_INCREMENT PRIMARY KEY,

    -- Circadian day anchor
    day DATE NOT NULL,

    -- Canonical timestamps
    start_ts DATETIME NOT NULL,
    end_ts   DATETIME NOT NULL,

    -- Domain fields
    session_id   VARCHAR(64) NOT NULL,
    session_type VARCHAR(32) NULL,

    lowest_hr INT NULL,
    avg_hr    INT NULL,
    avg_hrv   INT NULL,

    mood VARCHAR(32) NULL,

    hr_array     JSON NULL,
    hrv_array    JSON NULL,
    motion_array JSON NULL,

    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,

    UNIQUE KEY unique_session (day, session_id),
    UNIQUE KEY unique_session_id (session_id),

    INDEX idx_start_ts (start_ts),
    INDEX idx_session_type (session_type)
);

CREATE TABLE IF NOT EXISTS workouts (
    workout_id VARCHAR(64) PRIMARY KEY,

    -- Circadian day anchor
    day DATE NOT NULL,

    -- Canonical timestamps
    start_ts DATETIME NOT NULL,
    end_ts   DATETIME NOT NULL,

    -- Domain fields
    session_type    VARCHAR(32) NOT NULL,
    distance_mi     DOUBLE,
    pace_min_per_mile DOUBLE,

    avg_hr          INT,
    max_hr          INT,
    hr_drift        DOUBLE,

    elevation_gain  DOUBLE,
    calories        DOUBLE,
    cal_per_min     DOUBLE,
    cal_per_mile    DOUBLE,

    avg_cadence     DOUBLE,
    avg_power       DOUBLE,

    splits_array    JSON NULL,
    hr_array        JSON NULL,

    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,

    -- Indexes
    INDEX idx_start_ts (start_ts),
    INDEX idx_session_type (session_type),
    INDEX idx_day (day)
);

-- ============================================================================
-- PER-SOURCE DAILY METRICS
-- ============================================================================
CREATE TABLE IF NOT EXISTS oura_metrics (
    day DATE PRIMARY KEY,

    -- OURA DAILY STRESS
    stress_high INT,
    recovery_high INT,
    sr_summary VARCHAR(32),

    -- OURA READINESS
    readiness_score INT,
    hrv_balance INT,
    activity_balance INT,
    body_temperature INT,
    previous_day_activity INT,
    previous_night INT,
    recovery_index INT,
    resting_hr_score INT,
    sleep_balance INT,
    sleep_regularity INT,
    temperature_deviation DOUBLE,
    temperature_trend_deviation DOUBLE,

    -- NIGHTLY SLEEP AGGREGATES (from Oura sleep)
    nightly_sleep_duration INT,          -- seconds
    nightly_efficiency INT,              -- percent
    nightly_avg_hr INT,
    nightly_lowest_hr INT,
    nightly_avg_hrv INT,
    nightly_respiratory_rate DOUBLE,

    -- PROVENANCE
    fetched_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS apple_metrics (
    day DATE PRIMARY KEY,

    -- APPLE LONG-TERM PHYSIOLOGY (from workout context)
    apple_resting_hr DOUBLE,
    apple_hrv_sdnn DOUBLE,
    apple_vo2max DOUBLE,
    apple_walking_hr DOUBLE,
    apple_cardio_recovery DOUBLE,

    -- APPLE DAILY HR AGGREGATES (from daily_hr block)
    daily_avg_hr DOUBLE,
    daily_min_hr INT,
    daily_max_hr INT,
    daily_hr_sample_count INT,

    -- PROVENANCE
    fetched_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS derived_metrics (
    day DATE PRIMARY KEY,

    -- Z-SCORES (cross-source second pass)
    z_resting_hr DOUBLE,
    z_hrv_sdnn DOUBLE,
    z_vo2max DOUBLE,
    z_walking_hr DOUBLE,
    z_cardio_recovery DOUBLE,
    z_temperature DOUBLE,
    z_respiratory_rate DOUBLE,

    -- 7-DAY ROLLING MEAN
    mean7_resting_hr DOUBLE,
    mean7_hrv_sdnn DOUBLE,
    mean7_vo2max DOUBLE,
    mean7_walking_hr DOUBLE,
    mean7_cardio_recovery DOUBLE,
    mean7_temperature DOUBLE,
    mean7_respiratory_rate DOUBLE,

    -- 7-DAY ROLLING STD
    std7_resting_hr DOUBLE,
    std7_hrv_sdnn DOUBLE,
    std7_vo2max DOUBLE,
    std7_walking_hr DOUBLE,
    std7_cardio_recovery DOUBLE,
    std7_temperature DOUBLE,
    std7_respiratory_rate DOUBLE,

    -- PROVENANCE
    computed_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS daily_hr_samples (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,

    -- Circadian day anchor
    day DATE NOT NULL,

    -- Timestamp of the sample (local naive datetime)
    sample_ts DATETIME NOT NULL,

    -- Heart rate in BPM
    bpm INT NOT NULL,

    -- Optional: link back to the workout or source file
    source VARCHAR(32),

    INDEX idx_day (day),
    INDEX idx_day_ts (day, sample_ts)
);

-- ============================================================================
-- STRESS SAMPLES (3rd data source: Extracted Oura "Daytime Stress" screenshots)
-- 15-minute stress zones are not exposed by the Oura API, so they are scraped
-- from app screenshots into backend/stresscharts/stress_zones_YYYY-MM-DD.csv and
-- imported here. A single chart spans the 04:00 boundary, so each point is
-- bucketed to its own circadian day by sample_ts (find_circadian_day). The
-- importer upserts on sample_ts (last-wins), so re-importing is additive and a
-- circadian day assembled from two files is never wiped. Modeled on
-- daily_hr_samples. The 96-bin grid and per-day rollup are derived in the
-- bundler, not stored.
-- ============================================================================
CREATE TABLE IF NOT EXISTS stress_samples (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,

    -- Circadian day anchor (04:00 rule), denormalized for fast day fetches.
    day DATE NOT NULL,

    -- Timestamp of the 15-minute stress point (naive local datetime).
    sample_ts DATETIME NOT NULL,

    -- One of: 'stressed', 'engaged', 'relaxed', 'restored'.
    zone VARCHAR(16) NOT NULL,

    -- Provenance of the sample.
    source VARCHAR(32) DEFAULT 'oura_screenshot',

    -- sample_ts is unique because its circadian day is a pure function of it,
    -- which the importer relies on for the last-wins upsert.
    UNIQUE KEY uq_sample_ts (sample_ts),
    INDEX idx_day (day),
    INDEX idx_day_ts (day, sample_ts)
);

-- ============================================================================
-- NOTE_CONTENT TABLE
-- Stores the actual note body with automatic timestamps. Referenced by notes.
-- ============================================================================
CREATE TABLE IF NOT EXISTS note_content (
    -- Primary key, auto-incremented
    id INT AUTO_INCREMENT PRIMARY KEY,
    
    -- Note content (max 240 characters)
    content VARCHAR(240) NOT NULL,
    
    -- Timestamp when note was created
    -- Automatically set to current time on INSERT
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    
    -- Timestamp when note was last modified
    -- Automatically updated on any UPDATE
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP
);

-- ============================================================================
-- NOTES TABLE
-- Associates a note (note_content) with a point in time and a period type
-- (day / week / month / year). The note body lives in note_content.
-- ============================================================================
CREATE TABLE IF NOT EXISTS notes (
    id INT AUTO_INCREMENT PRIMARY KEY,

    -- Canonical timestamp for the note
    ts DATETIME NOT NULL,

    -- Foreign key to the note body in note_content
    note_id INT NOT NULL,
    
    -- Note type/category (required)
    -- TINYINT for space efficiency (values 0-255)
    -- Type values:
    --   0 = Day (daily note)
    --   1 = Week (weekly note)
    --   2 = Month (monthly note)
    --   3 = Year (yearly note)
    note_type TINYINT NOT NULL,

    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,
    
    FOREIGN KEY (note_id) REFERENCES note_content(id),

    -- Indexes for fast filtering and joins
    INDEX idx_ts (ts),
    INDEX idx_note_id (note_id),
    INDEX idx_type (note_type)
);

-- ============================================================================
-- FOOD_TYPES TABLE
-- Catalog of food items with type, qualifiers, and health score.
-- Note: id is NOT auto-incremented — ids are assigned manually so that Coffee
-- can be pinned to id = 1 (the UI special-cases it on the timeline).
-- ============================================================================
CREATE TABLE IF NOT EXISTS food_types (
    -- Primary key. AUTO_INCREMENT so the user doesn't hand-maintain ids; Coffee
    -- is seeded as id 1 (the UI special-cases it on the timeline).
    id INT AUTO_INCREMENT PRIMARY KEY,

    -- Name of the food item (e.g., "Coffee", "Bread", "Egg")
    food_name VARCHAR(120) NOT NULL,

    -- Category/type used for sorting in UI (e.g., breakfast, veggie)
    food_type VARCHAR(60) NOT NULL,

    -- Optional qualifiers (e.g., black, sourdough, organic)
    qualifiers VARCHAR(120) DEFAULT NULL,

    -- Relative health score (-1, 0, 1, 2, etc.)
    score TINYINT NOT NULL DEFAULT 0,

    -- Timestamp when this food entry was created
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,

    -- Timestamp when this food entry was last modified
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP
);

-- ============================================================================
-- FOODS TABLE
-- Log of consumed foods (point events) with timestamps, quantities, details.
-- A food is a point event: end_ts is always NULL, kept for consistency with
-- the duration-bearing event tables (NULL end_ts == point event).
-- ============================================================================
CREATE TABLE IF NOT EXISTS foods (
    id INT AUTO_INCREMENT PRIMARY KEY,

    -- Canonical timestamps (point event: end_ts is always NULL)
    start_ts DATETIME NOT NULL,
    end_ts   DATETIME DEFAULT NULL,

    -- Domain fields
    food_id INT NOT NULL,
    qty TINYINT NOT NULL DEFAULT 1,
    details VARCHAR(240) DEFAULT NULL,

    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,

    FOREIGN KEY (food_id) REFERENCES food_types(id),

    -- Indexes for fast filtering and joins
    INDEX idx_start_ts (start_ts),
    INDEX idx_food_id (food_id)
);

CREATE TABLE IF NOT EXISTS work_types (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    item        VARCHAR(60) NOT NULL,
    details     VARCHAR(160),
    created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS work_sessions (
    id INT AUTO_INCREMENT PRIMARY KEY,

    -- Canonical timestamps
    start_ts DATETIME NOT NULL,
    end_ts   DATETIME DEFAULT NULL,

    -- Domain fields
    type_id     INT NOT NULL,     -- domain of work (coding, writing, planning)
    details     VARCHAR(240),     -- long-form notes

    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,

    FOREIGN KEY (type_id) REFERENCES work_types(id)
        ON DELETE CASCADE,

    INDEX idx_start_ts (start_ts),
    INDEX idx_type_id (type_id)
);


-- ============================================================================
-- Legacy Nightstar stress tables, superseded by stress_samples above.
-- daily_stress and daily_stress_bins were redundant (raw minute-offset rows vs
-- the same data collapsed to a 96-bin index), and daily_stress_summary was a
-- materialized rollup — all three were renderer-coupled. Stress is now stored
-- as raw timestamped points (stress_samples) with bins/summary derived in the
-- bundler. These DROPs are transitional and can be removed once every database
-- has been migrated.
-- ============================================================================
DROP TABLE IF EXISTS daily_stress;
DROP TABLE IF EXISTS daily_stress_bins;
DROP TABLE IF EXISTS daily_stress_summary;
