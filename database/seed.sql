-- ═══════════════════════════════════════════════════════════════════
-- AutoSocial AI — Seed Data (dev / demo)
-- Place at: autosocial/seed.sql
-- Run AFTER schema.sql:  mysql -u root -p autosocial_db < seed.sql
-- ═══════════════════════════════════════════════════════════════════

USE autosocial_db;

-- Disable key checks during bulk insert
SET FOREIGN_KEY_CHECKS = 0;
SET SQL_MODE = '';


-- ────────────────────────────────────────────
-- USERS
-- Passwords are bcrypt hashes of 'Password@123'
-- ────────────────────────────────────────────

INSERT INTO users
    (id, uuid, email, username, hashed_password, full_name, timezone, is_active, is_verified, is_superuser, plan)
VALUES
    (1,  UUID(), 'admin@autosocial.ai',      'admin',       '$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/LewFdDfWVTHNHBi5a', 'AutoSocial Admin',   'Asia/Kolkata', 1, 1, 1, 'enterprise'),
    (2,  UUID(), 'keerthana@example.com',    'keerthana',   '$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/LewFdDfWVTHNHBi5a', 'Keerthana V',        'Asia/Kolkata', 1, 1, 0, 'pro'),
    (3,  UUID(), 'priya@startup.io',         'priya_ds',    '$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/LewFdDfWVTHNHBi5a', 'Priya Startup',      'Asia/Kolkata', 1, 1, 0, 'business'),
    (4,  UUID(), 'demo@autosocial.ai',       'demo_user',   '$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/LewFdDfWVTHNHBi5a', 'Demo User',          'UTC',          1, 1, 0, 'free');


-- ────────────────────────────────────────────
-- SOCIAL ACCOUNTS (fake tokens for dev)
-- ────────────────────────────────────────────

INSERT INTO social_accounts
    (user_id, platform, platform_user_id, platform_username, display_name,
     access_token, token_expires_at, is_active, last_synced_at)
VALUES
    -- Keerthana's accounts
    (2, 'instagram', 'ig_12345678',  'keerthana_ai',   'Keerthana AI',   'FAKE_IG_ACCESS_TOKEN_DEV_001',   DATE_ADD(NOW(), INTERVAL 60 DAY), 1, NOW()),
    (2, 'facebook',  'fb_87654321',  'keerthana.page', 'Keerthana Page', 'FAKE_FB_ACCESS_TOKEN_DEV_002',   DATE_ADD(NOW(), INTERVAL 60 DAY), 1, NOW()),
    (2, 'linkedin',  'li_55512345',  'keerthana-v',    'Keerthana V',    'FAKE_LI_ACCESS_TOKEN_DEV_003',   DATE_ADD(NOW(), INTERVAL 60 DAY), 1, NOW()),

    -- Priya's accounts
    (3, 'instagram', 'ig_99988877',  'priya_startup',  'Priya Startup',  'FAKE_IG_ACCESS_TOKEN_DEV_004',   DATE_ADD(NOW(), INTERVAL 60 DAY), 1, NOW()),
    (3, 'linkedin',  'li_11122233',  'priya-ds',       'Priya DS',       'FAKE_LI_ACCESS_TOKEN_DEV_005',   DATE_ADD(NOW(), INTERVAL 60 DAY), 1, NOW()),

    -- Demo accounts
    (4, 'instagram', 'ig_00000001',  'demo_account',   'Demo Account',   'FAKE_IG_ACCESS_TOKEN_DEV_006',   DATE_ADD(NOW(), INTERVAL 60 DAY), 1, NOW());


-- ────────────────────────────────────────────
-- POSTS
-- ────────────────────────────────────────────

INSERT INTO posts
    (id, uuid, user_id, title, content, hashtags, platforms, status,
     scheduled_at, published_at, ai_generated)
VALUES
    (1, UUID(), 2,
     'AI in Tamil Nadu Startups',
     'Exciting times for AI startups in Tamil Nadu! 🚀 The ecosystem is growing fast, with Trichy and Chennai leading innovation. Proud to be part of this wave. #AI #TamilNadu #Startup',
     '["AI","TamilNadu","Startup","Trichy"]',
     '["instagram","linkedin"]',
     'published',
     '2025-05-01 09:00:00',
     '2025-05-01 09:00:12',
     1),

    (2, UUID(), 2,
     'n8n Automation Workshop',
     'Just wrapped up our peer workshop on n8n automation! 🤖 Covered webhook triggers, HTTP nodes, and real-world AI integration. Amazing energy from the team. #n8n #Automation #AIWorkflow',
     '["n8n","Automation","AIWorkflow","Workshop"]',
     '["instagram","facebook","linkedin"]',
     'published',
     '2025-05-15 10:30:00',
     '2025-05-15 10:30:08',
     0),

    (3, UUID(), 2,
     'Smart Attendance System Launch',
     'Thrilled to share our AI-Driven Smart Attendance System 🎓 using Face Recognition + Telegram Bot + Twilio! Real-time alerts to parents, zero manual effort. #FaceRecognition #EdTech #Python',
     '["FaceRecognition","EdTech","Python","AIProject"]',
     '["instagram","linkedin"]',
     'scheduled',
     DATE_ADD(NOW(), INTERVAL 2 DAY),
     NULL,
     1),

    (4, UUID(), 3,
     'Data Science for Agriculture',
     'How predictive analytics can help Tamil Nadu farmers plan better crop cycles 🌾 — a thread on applied data science for real-world impact. #DataScience #Agriculture #Tamil',
     '["DataScience","Agriculture","Impact"]',
     '["linkedin","facebook"]',
     'draft',
     NULL,
     NULL,
     0),

    (5, UUID(), 4,
     'Welcome to AutoSocial AI',
     'Hello World! 🌍 Just connected AutoSocial AI to my social accounts. Can\'t wait to automate my content strategy! #AutoSocial #SocialMedia #AI',
     '["AutoSocial","SocialMedia","AI"]',
     '["instagram"]',
     'published',
     DATE_SUB(NOW(), INTERVAL 1 DAY),
     DATE_SUB(NOW(), INTERVAL 1 DAY),
     0);


-- ────────────────────────────────────────────
-- POST RESULTS
-- ────────────────────────────────────────────

INSERT INTO post_results
    (post_id, social_account_id, platform, status, platform_post_id, platform_post_url, published_at)
VALUES
    -- Post 1 → instagram + linkedin
    (1, 1, 'instagram', 'success', 'IG_POST_001', 'https://www.instagram.com/p/IG_POST_001/', '2025-05-01 09:00:12'),
    (1, 3, 'linkedin',  'success', 'LI_POST_001', 'https://www.linkedin.com/posts/LI_POST_001', '2025-05-01 09:00:15'),

    -- Post 2 → instagram + facebook + linkedin
    (2, 1, 'instagram', 'success', 'IG_POST_002', 'https://www.instagram.com/p/IG_POST_002/', '2025-05-15 10:30:08'),
    (2, 2, 'facebook',  'success', 'FB_POST_001', 'https://www.facebook.com/permalink/FB_POST_001', '2025-05-15 10:30:10'),
    (2, 3, 'linkedin',  'failed',  NULL,           NULL, NULL),

    -- Post 5 → instagram
    (5, 6, 'instagram', 'success', 'IG_POST_003', 'https://www.instagram.com/p/IG_POST_003/', DATE_SUB(NOW(), INTERVAL 1 DAY));


-- ────────────────────────────────────────────
-- ANALYTICS
-- ────────────────────────────────────────────

INSERT INTO analytics
    (post_result_id, user_id, platform, stat_date,
     impressions, reach, likes, comments, shares, saves, clicks, engagement_rate)
VALUES
    -- Post 1 - Instagram (post_result_id = 1)
    (1, 2, 'instagram', '2025-05-01', 4200, 3800, 312, 47, 88, 130, 220, 0.1376),
    (1, 2, 'instagram', '2025-05-02', 1100, 950,  45,  8,  12, 22,  60, 0.0791),
    (1, 2, 'instagram', '2025-05-03', 620,  580,  18,  3,  4,  9,   25, 0.0548),

    -- Post 1 - LinkedIn (post_result_id = 2)
    (2, 2, 'linkedin',  '2025-05-01', 8900, 8200, 540, 63, 112, 0,  340, 0.0814),
    (2, 2, 'linkedin',  '2025-05-02', 2100, 1900, 98,  15, 22,  0,  110, 0.0643),

    -- Post 2 - Instagram (post_result_id = 3)
    (3, 2, 'instagram', '2025-05-15', 6700, 6100, 490, 72, 145, 210, 310, 0.1369),
    (3, 2, 'instagram', '2025-05-16', 1800, 1600, 78,  11, 25,  40,  88, 0.0856),

    -- Post 2 - Facebook (post_result_id = 4)
    (4, 2, 'facebook',  '2025-05-15', 3200, 2900, 180, 29, 55,  0,  140, 0.0825),

    -- Post 5 - Instagram (post_result_id = 6)
    (6, 4, 'instagram', CURDATE() - INTERVAL 1 DAY, 890, 810, 62, 8, 14, 28, 45, 0.1258);


-- ────────────────────────────────────────────
-- NOTIFICATION TEMPLATES
-- ────────────────────────────────────────────

INSERT INTO notification_templates
    (name, channel, subject, body, variables, is_active)
VALUES
    ('post_published_email', 'email',
     'Your post is live on {{platform}}!',
     'Hi {{user_name}},\n\nGreat news! Your post "{{post_title}}" has been successfully published on {{platform}}.\n\nView it here: {{post_url}}\n\nKeep creating!\nAutoSocial AI',
     '["{{user_name}}","{{platform}}","{{post_title}}","{{post_url}}"]',
     1),

    ('post_failed_email', 'email',
     'Post failed on {{platform}}',
     'Hi {{user_name}},\n\nUnfortunately your post "{{post_title}}" failed to publish on {{platform}}.\n\nReason: {{error_message}}\n\nPlease retry from your dashboard.\n\nAutoSocial AI',
     '["{{user_name}}","{{platform}}","{{post_title}}","{{error_message}}"]',
     1),

    ('post_published_telegram', 'telegram',
     NULL,
     '✅ *Post Published!*\n\n📝 {{post_title}}\n📱 Platform: {{platform}}\n🔗 [View Post]({{post_url}})',
     '["{{post_title}}","{{platform}}","{{post_url}}"]',
     1),

    ('post_scheduled_telegram', 'telegram',
     NULL,
     '🗓 *Post Scheduled!*\n\n📝 {{post_title}}\n📱 Platforms: {{platforms}}\n⏰ Scheduled for: {{scheduled_at}}',
     '["{{post_title}}","{{platforms}}","{{scheduled_at}}"]',
     1),

    ('weekly_analytics_email', 'email',
     'Your Weekly Social Media Report 📊',
     'Hi {{user_name}},\n\nHere is your performance summary for the week of {{week_start}}:\n\n📈 Total Impressions: {{impressions}}\n❤️  Total Likes: {{likes}}\n💬 Total Comments: {{comments}}\n🔁 Total Shares: {{shares}}\n\nKeep up the great work!\nAutoSocial AI Team',
     '["{{user_name}}","{{week_start}}","{{impressions}}","{{likes}}","{{comments}}","{{shares}}"]',
     1),

    ('token_expiry_email', 'email',
     'Action Required: Reconnect your {{platform}} account',
     'Hi {{user_name}},\n\nYour {{platform}} access token will expire in {{days_remaining}} days.\n\nPlease reconnect your account at: {{reconnect_url}}\n\nAutoSocial AI',
     '["{{user_name}}","{{platform}}","{{days_remaining}}","{{reconnect_url}}"]',
     1);


-- ────────────────────────────────────────────
-- SCHEDULER JOBS
-- ────────────────────────────────────────────

INSERT INTO scheduler_jobs
    (post_id, user_id, run_at, status, attempts)
VALUES
    (3, 2, DATE_ADD(NOW(), INTERVAL 2 DAY), 'queued', 0);


-- ────────────────────────────────────────────
-- AUDIT LOGS (sample entries)
-- ────────────────────────────────────────────

INSERT INTO audit_logs
    (user_id, action, entity_type, entity_id, ip_address, details)
VALUES
    (2, 'user.login',        'user', 2,  '127.0.0.1', '{"method": "password"}'),
    (2, 'post.created',      'post', 1,  '127.0.0.1', '{"platforms": ["instagram","linkedin"]}'),
    (2, 'post.published',    'post', 1,  NULL,         '{"triggered_by": "scheduler"}'),
    (2, 'post.created',      'post', 2,  '127.0.0.1', '{"platforms": ["instagram","facebook","linkedin"]}'),
    (2, 'account.connected', 'social_account', 1, '127.0.0.1', '{"platform": "instagram"}'),
    (3, 'user.login',        'user', 3,  '10.0.0.5',  '{"method": "password"}'),
    (3, 'post.created',      'post', 4,  '10.0.0.5',  '{"platforms": ["linkedin","facebook"]}'),
    (4, 'user.login',        'user', 4,  '192.168.1.10', '{"method": "password"}'),
    (4, 'post.published',    'post', 5,  NULL,          '{"triggered_by": "manual"}');


SET FOREIGN_KEY_CHECKS = 1;
