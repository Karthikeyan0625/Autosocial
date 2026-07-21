-- ═══════════════════════════════════════════════════════════════════
-- AutoSocial AI — MySQL Schema
-- Place at: autosocial/schema.sql
-- Run with: mysql -u root -p autosocial_db < schema.sql
-- ═══════════════════════════════════════════════════════════════════

SET FOREIGN_KEY_CHECKS = 0;
SET SQL_MODE = 'STRICT_TRANS_TABLES,NO_ZERO_DATE,NO_ZERO_IN_DATE,ERROR_FOR_DIVISION_BY_ZERO';

CREATE DATABASE IF NOT EXISTS autosocial_db
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE autosocial_db;


-- ────────────────────────────────────────────
-- USERS
-- ────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS users (
    id              INT UNSIGNED    NOT NULL AUTO_INCREMENT,
    uuid            CHAR(36)        NOT NULL UNIQUE DEFAULT (UUID()),
    email           VARCHAR(255)    NOT NULL UNIQUE,
    username        VARCHAR(60)     NOT NULL UNIQUE,
    hashed_password VARCHAR(255)    NOT NULL,
    full_name       VARCHAR(120),
    avatar_url      TEXT,
    timezone        VARCHAR(60)     NOT NULL DEFAULT 'Asia/Kolkata',
    is_active       TINYINT(1)      NOT NULL DEFAULT 1,
    is_verified     TINYINT(1)      NOT NULL DEFAULT 0,
    is_superuser    TINYINT(1)      NOT NULL DEFAULT 0,
    plan            ENUM('free','pro','business','enterprise')
                                    NOT NULL DEFAULT 'free',
    created_at      DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP
                                    ON UPDATE CURRENT_TIMESTAMP,
    last_login_at   DATETIME,
    PRIMARY KEY (id),
    INDEX idx_users_email     (email),
    INDEX idx_users_username  (username),
    INDEX idx_users_uuid      (uuid)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- ────────────────────────────────────────────
-- REFRESH TOKENS (JWT rotation)
-- ────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS refresh_tokens (
    id          INT UNSIGNED    NOT NULL AUTO_INCREMENT,
    user_id     INT UNSIGNED    NOT NULL,
    token_hash  VARCHAR(255)    NOT NULL UNIQUE,
    expires_at  DATETIME        NOT NULL,
    revoked     TINYINT(1)      NOT NULL DEFAULT 0,
    created_at  DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    INDEX idx_rt_user   (user_id),
    INDEX idx_rt_hash   (token_hash),
    CONSTRAINT fk_rt_user
        FOREIGN KEY (user_id) REFERENCES users(id)
        ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- ────────────────────────────────────────────
-- SOCIAL ACCOUNTS
-- ────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS social_accounts (
    id                  INT UNSIGNED    NOT NULL AUTO_INCREMENT,
    user_id             INT UNSIGNED    NOT NULL,
    platform            ENUM('instagram','facebook','linkedin','twitter','tiktok')
                                        NOT NULL,
    platform_user_id    VARCHAR(120)    NOT NULL,
    platform_username   VARCHAR(120),
    display_name        VARCHAR(120),
    profile_picture_url TEXT,
    access_token        TEXT            NOT NULL,
    refresh_token       TEXT,
    token_expires_at    DATETIME,
    page_id             VARCHAR(120),   -- Facebook page / LinkedIn org
    page_name           VARCHAR(120),
    scopes              TEXT,           -- comma-separated OAuth scopes
    is_active           TINYINT(1)      NOT NULL DEFAULT 1,
    last_synced_at      DATETIME,
    created_at          DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at          DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP
                                        ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_account_platform (user_id, platform, platform_user_id),
    INDEX idx_sa_user       (user_id),
    INDEX idx_sa_platform   (platform),
    CONSTRAINT fk_sa_user
        FOREIGN KEY (user_id) REFERENCES users(id)
        ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- ────────────────────────────────────────────
-- POSTS
-- ────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS posts (
    id              INT UNSIGNED    NOT NULL AUTO_INCREMENT,
    uuid            CHAR(36)        NOT NULL UNIQUE DEFAULT (UUID()),
    user_id         INT UNSIGNED    NOT NULL,
    title           VARCHAR(255),
    content         TEXT            NOT NULL,
    media_urls      JSON,           -- array of uploaded media URLs
    hashtags        JSON,           -- array of strings
    status          ENUM('draft','scheduled','published','failed','cancelled')
                                    NOT NULL DEFAULT 'draft',
    platforms       JSON            NOT NULL,
                                    -- array: ["instagram","facebook","linkedin"]
    scheduled_at    DATETIME,
    published_at    DATETIME,
    ai_generated    TINYINT(1)      NOT NULL DEFAULT 0,
    ai_prompt       TEXT,
    n8n_workflow_id VARCHAR(120),   -- n8n execution id for tracking
    created_at      DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP
                                    ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    INDEX idx_posts_user        (user_id),
    INDEX idx_posts_status      (status),
    INDEX idx_posts_scheduled   (scheduled_at),
    INDEX idx_posts_uuid        (uuid),
    CONSTRAINT fk_posts_user
        FOREIGN KEY (user_id) REFERENCES users(id)
        ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- ────────────────────────────────────────────
-- POST RESULTS (per-platform publish outcome)
-- ────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS post_results (
    id                  INT UNSIGNED    NOT NULL AUTO_INCREMENT,
    post_id             INT UNSIGNED    NOT NULL,
    social_account_id   INT UNSIGNED    NOT NULL,
    platform            ENUM('instagram','facebook','linkedin','twitter','tiktok')
                                        NOT NULL,
    status              ENUM('pending','success','failed')
                                        NOT NULL DEFAULT 'pending',
    platform_post_id    VARCHAR(255),   -- ID returned by the platform
    platform_post_url   TEXT,
    error_message       TEXT,
    error_code          VARCHAR(60),
    published_at        DATETIME,
    created_at          DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at          DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP
                                        ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    INDEX idx_pr_post           (post_id),
    INDEX idx_pr_account        (social_account_id),
    INDEX idx_pr_platform       (platform),
    CONSTRAINT fk_pr_post
        FOREIGN KEY (post_id) REFERENCES posts(id)
        ON DELETE CASCADE,
    CONSTRAINT fk_pr_account
        FOREIGN KEY (social_account_id) REFERENCES social_accounts(id)
        ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- ────────────────────────────────────────────
-- ANALYTICS (aggregated daily stats per post × platform)
-- ────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS analytics (
    id                  INT UNSIGNED    NOT NULL AUTO_INCREMENT,
    post_result_id      INT UNSIGNED    NOT NULL,
    user_id             INT UNSIGNED    NOT NULL,
    platform            ENUM('instagram','facebook','linkedin','twitter','tiktok')
                                        NOT NULL,
    stat_date           DATE            NOT NULL,
    impressions         INT UNSIGNED    NOT NULL DEFAULT 0,
    reach               INT UNSIGNED    NOT NULL DEFAULT 0,
    likes               INT UNSIGNED    NOT NULL DEFAULT 0,
    comments            INT UNSIGNED    NOT NULL DEFAULT 0,
    shares              INT UNSIGNED    NOT NULL DEFAULT 0,
    saves               INT UNSIGNED    NOT NULL DEFAULT 0,
    clicks              INT UNSIGNED    NOT NULL DEFAULT 0,
    video_views         INT UNSIGNED    NOT NULL DEFAULT 0,
    engagement_rate     DECIMAL(6,4)    NOT NULL DEFAULT 0.0000,
    fetched_at          DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_analytics_daily (post_result_id, stat_date),
    INDEX idx_ana_user      (user_id),
    INDEX idx_ana_platform  (platform),
    INDEX idx_ana_date      (stat_date),
    CONSTRAINT fk_ana_result
        FOREIGN KEY (post_result_id) REFERENCES post_results(id)
        ON DELETE CASCADE,
    CONSTRAINT fk_ana_user
        FOREIGN KEY (user_id) REFERENCES users(id)
        ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- ────────────────────────────────────────────
-- AI GENERATION LOGS
-- ────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS ai_logs (
    id              INT UNSIGNED    NOT NULL AUTO_INCREMENT,
    user_id         INT UNSIGNED    NOT NULL,
    post_id         INT UNSIGNED,
    model           VARCHAR(60)     NOT NULL DEFAULT 'gpt-4o',
    prompt_tokens   INT UNSIGNED    NOT NULL DEFAULT 0,
    output_tokens   INT UNSIGNED    NOT NULL DEFAULT 0,
    total_tokens    INT UNSIGNED    NOT NULL DEFAULT 0,
    cost_usd        DECIMAL(10,6)   NOT NULL DEFAULT 0.000000,
    platform        VARCHAR(30),
    prompt_summary  TEXT,
    status          ENUM('success','failed') NOT NULL DEFAULT 'success',
    error_message   TEXT,
    duration_ms     INT UNSIGNED,
    created_at      DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    INDEX idx_al_user   (user_id),
    INDEX idx_al_post   (post_id),
    CONSTRAINT fk_al_user
        FOREIGN KEY (user_id) REFERENCES users(id)
        ON DELETE CASCADE,
    CONSTRAINT fk_al_post
        FOREIGN KEY (post_id) REFERENCES posts(id)
        ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- ────────────────────────────────────────────
-- NOTIFICATION TEMPLATES
-- ────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS notification_templates (
    id          INT UNSIGNED    NOT NULL AUTO_INCREMENT,
    name        VARCHAR(80)     NOT NULL UNIQUE,
    channel     ENUM('email','telegram','push') NOT NULL,
    subject     VARCHAR(255),
    body        TEXT            NOT NULL,
    variables   JSON,           -- documented placeholders e.g. ["{{user_name}}"]
    is_active   TINYINT(1)      NOT NULL DEFAULT 1,
    created_at  DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- ────────────────────────────────────────────
-- NOTIFICATION LOGS
-- ────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS notification_logs (
    id              INT UNSIGNED    NOT NULL AUTO_INCREMENT,
    user_id         INT UNSIGNED    NOT NULL,
    template_id     INT UNSIGNED,
    channel         ENUM('email','telegram','push') NOT NULL,
    recipient       VARCHAR(255)    NOT NULL,
    subject         VARCHAR(255),
    body            TEXT,
    status          ENUM('pending','sent','failed') NOT NULL DEFAULT 'pending',
    error_message   TEXT,
    sent_at         DATETIME,
    created_at      DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    INDEX idx_nl_user       (user_id),
    INDEX idx_nl_template   (template_id),
    CONSTRAINT fk_nl_user
        FOREIGN KEY (user_id) REFERENCES users(id)
        ON DELETE CASCADE,
    CONSTRAINT fk_nl_template
        FOREIGN KEY (template_id) REFERENCES notification_templates(id)
        ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- ────────────────────────────────────────────
-- SCHEDULER JOBS (n8n-backed cron queue)
-- ────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS scheduler_jobs (
    id              INT UNSIGNED    NOT NULL AUTO_INCREMENT,
    post_id         INT UNSIGNED    NOT NULL,
    user_id         INT UNSIGNED    NOT NULL,
    run_at          DATETIME        NOT NULL,
    status          ENUM('queued','running','done','failed','cancelled')
                                    NOT NULL DEFAULT 'queued',
    attempts        TINYINT UNSIGNED NOT NULL DEFAULT 0,
    max_attempts    TINYINT UNSIGNED NOT NULL DEFAULT 3,
    n8n_exec_id     VARCHAR(120),
    last_error      TEXT,
    created_at      DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP
                                    ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    INDEX idx_sj_run_at     (run_at),
    INDEX idx_sj_status     (status),
    INDEX idx_sj_user       (user_id),
    CONSTRAINT fk_sj_post
        FOREIGN KEY (post_id) REFERENCES posts(id)
        ON DELETE CASCADE,
    CONSTRAINT fk_sj_user
        FOREIGN KEY (user_id) REFERENCES users(id)
        ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- ────────────────────────────────────────────
-- MEDIA LIBRARY
-- ────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS media_files (
    id              INT UNSIGNED    NOT NULL AUTO_INCREMENT,
    uuid            CHAR(36)        NOT NULL UNIQUE DEFAULT (UUID()),
    user_id         INT UNSIGNED    NOT NULL,
    filename        VARCHAR(255)    NOT NULL,
    original_name   VARCHAR(255),
    mime_type       VARCHAR(80)     NOT NULL,
    size_bytes      INT UNSIGNED    NOT NULL DEFAULT 0,
    width           SMALLINT UNSIGNED,
    height          SMALLINT UNSIGNED,
    storage_url     TEXT            NOT NULL,  -- S3 / Cloudinary / local
    thumbnail_url   TEXT,
    alt_text        VARCHAR(255),
    created_at      DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    INDEX idx_mf_user (user_id),
    CONSTRAINT fk_mf_user
        FOREIGN KEY (user_id) REFERENCES users(id)
        ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- ────────────────────────────────────────────
-- AUDIT LOG
-- ────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS audit_logs (
    id          INT UNSIGNED    NOT NULL AUTO_INCREMENT,
    user_id     INT UNSIGNED,
    action      VARCHAR(80)     NOT NULL,   -- e.g. 'post.created', 'user.login'
    entity_type VARCHAR(60),
    entity_id   INT UNSIGNED,
    ip_address  VARCHAR(45),
    user_agent  TEXT,
    details     JSON,
    created_at  DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    INDEX idx_audit_user    (user_id),
    INDEX idx_audit_action  (action),
    INDEX idx_audit_entity  (entity_type, entity_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


SET FOREIGN_KEY_CHECKS = 1;
