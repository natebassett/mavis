-- A database made by version 0.2.0 after an invented conversation. It is used to test upgrades.
BEGIN TRANSACTION;
CREATE TABLE action_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        request_id TEXT NOT NULL,
        at TEXT NOT NULL,
        stage TEXT NOT NULL,
        summary TEXT NOT NULL,
        message TEXT NOT NULL,
        steps TEXT NOT NULL,
        member_id TEXT,
        method TEXT NOT NULL,
        confidence REAL NOT NULL
    );
INSERT INTO "action_events" VALUES(1,'request-1','2026-12-01T18:33:00+00:00','planned','turn on the Kitchen Main Light','Planned.','[{"action": "set-power", "target": "kitchen-main-light", "parameters": {"power": true}, "changes": {"power": true}, "risk": "low"}]','mavis-owner','typed',1.0);
INSERT INTO "action_events" VALUES(2,'request-1','2026-12-01T18:33:00+00:00','running','turn on the Kitchen Main Light','The risk is low, so I did not need to ask.','[{"action": "set-power", "target": "kitchen-main-light", "parameters": {"power": true}, "changes": {"power": true}, "risk": "low"}]','mavis-owner','typed',1.0);
INSERT INTO "action_events" VALUES(3,'request-1','2026-12-01T18:33:00+00:00','succeeded','turn on the Kitchen Main Light','Turned on the Kitchen Main Light.','[{"action": "set-power", "target": "kitchen-main-light", "parameters": {"power": true}, "changes": {"power": true}, "risk": "low"}]','mavis-owner','typed',1.0);
INSERT INTO "action_events" VALUES(4,'request-2','2026-12-01T18:34:00+00:00','planned','turn on the Living Room Lamp, set the Living Room Lamp to 35% brightness and turn off the Kitchen Main Light','Planned.','[{"action": "set-power", "target": "living-room-lamp", "parameters": {"power": true}, "changes": {"power": true}, "risk": "low"}, {"action": "set-brightness", "target": "living-room-lamp", "parameters": {"brightness": 35}, "changes": {"brightness": 35}, "risk": "low"}, {"action": "set-power", "target": "kitchen-main-light", "parameters": {"power": false}, "changes": {"power": false}, "risk": "low"}]','mavis-owner','typed',1.0);
INSERT INTO "action_events" VALUES(5,'request-2','2026-12-01T18:34:00+00:00','running','turn on the Living Room Lamp, set the Living Room Lamp to 35% brightness and turn off the Kitchen Main Light','The risk is low, so I did not need to ask.','[{"action": "set-power", "target": "living-room-lamp", "parameters": {"power": true}, "changes": {"power": true}, "risk": "low"}, {"action": "set-brightness", "target": "living-room-lamp", "parameters": {"brightness": 35}, "changes": {"brightness": 35}, "risk": "low"}, {"action": "set-power", "target": "kitchen-main-light", "parameters": {"power": false}, "changes": {"power": false}, "risk": "low"}]','mavis-owner','typed',1.0);
INSERT INTO "action_events" VALUES(6,'request-2','2026-12-01T18:34:00+00:00','succeeded','turn on the Living Room Lamp, set the Living Room Lamp to 35% brightness and turn off the Kitchen Main Light','Movie Time is set. Changed: Living Room Lamp, Kitchen Main Light.','[{"action": "set-power", "target": "living-room-lamp", "parameters": {"power": true}, "changes": {"power": true}, "risk": "low"}, {"action": "set-brightness", "target": "living-room-lamp", "parameters": {"brightness": 35}, "changes": {"brightness": 35}, "risk": "low"}, {"action": "set-power", "target": "kitchen-main-light", "parameters": {"power": false}, "changes": {"power": false}, "risk": "low"}]','mavis-owner','typed',1.0);
INSERT INTO "action_events" VALUES(7,'request-3','2026-12-01T18:35:00+00:00','planned','unlock the Entrance Door Lock','Planned.','[{"action": "set-lock-state", "target": "entrance-door-lock", "parameters": {"locked": false}, "changes": {"locked": false}, "risk": "high"}]','mavis-owner','typed',1.0);
INSERT INTO "action_events" VALUES(8,'request-3','2026-12-01T18:35:00+00:00','waiting','unlock the Entrance Door Lock','This would unlock the Entrance Door Lock, which is high risk. Shall I go ahead?','[{"action": "set-lock-state", "target": "entrance-door-lock", "parameters": {"locked": false}, "changes": {"locked": false}, "risk": "high"}]','mavis-owner','typed',1.0);
INSERT INTO "action_events" VALUES(9,'request-3','2026-12-01T18:36:00+00:00','approved','unlock the Entrance Door Lock','The answer was yes.','[{"action": "set-lock-state", "target": "entrance-door-lock", "parameters": {"locked": false}, "changes": {"locked": false}, "risk": "high"}]','mavis-owner','typed',1.0);
INSERT INTO "action_events" VALUES(10,'request-3','2026-12-01T18:36:00+00:00','running','unlock the Entrance Door Lock','The answer was yes.','[{"action": "set-lock-state", "target": "entrance-door-lock", "parameters": {"locked": false}, "changes": {"locked": false}, "risk": "high"}]','mavis-owner','typed',1.0);
INSERT INTO "action_events" VALUES(11,'request-3','2026-12-01T18:36:00+00:00','succeeded','unlock the Entrance Door Lock','Unlocked the Entrance Door Lock.','[{"action": "set-lock-state", "target": "entrance-door-lock", "parameters": {"locked": false}, "changes": {"locked": false}, "risk": "high"}]','mavis-owner','typed',1.0);
INSERT INTO "action_events" VALUES(12,'request-4','2026-12-01T18:37:00+00:00','planned','lock the Entrance Door Lock','Planned.','[{"action": "set-lock-state", "target": "entrance-door-lock", "parameters": {"locked": true}, "changes": {"locked": true}, "risk": "medium"}]','mavis-guest','typed',1.0);
INSERT INTO "action_events" VALUES(13,'request-4','2026-12-01T18:37:00+00:00','refused','lock the Entrance Door Lock','Guests may not lock the Entrance Door Lock.','[{"action": "set-lock-state", "target": "entrance-door-lock", "parameters": {"locked": true}, "changes": {"locked": true}, "risk": "medium"}]','mavis-guest','typed',1.0);
INSERT INTO "action_events" VALUES(14,'request-5','2026-12-01T18:38:00+00:00','planned','unlock the Entrance Door Lock','Planned.','[{"action": "set-lock-state", "target": "entrance-door-lock", "parameters": {"locked": false}, "changes": {}, "risk": "high"}]','mavis-owner','typed',1.0);
INSERT INTO "action_events" VALUES(15,'request-5','2026-12-01T18:38:00+00:00','waiting','unlock the Entrance Door Lock','This would unlock the Entrance Door Lock, which is high risk. Shall I go ahead?','[{"action": "set-lock-state", "target": "entrance-door-lock", "parameters": {"locked": false}, "changes": {}, "risk": "high"}]','mavis-owner','typed',1.0);
INSERT INTO "action_events" VALUES(16,'request-5','2026-12-01T18:39:00+00:00','cancelled','unlock the Entrance Door Lock','Cancelled. I will not unlock the Entrance Door Lock.','[{"action": "set-lock-state", "target": "entrance-door-lock", "parameters": {"locked": false}, "changes": {}, "risk": "high"}]','mavis-owner','typed',1.0);
CREATE TABLE memories (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        content TEXT NOT NULL,
        memory_type TEXT DEFAULT 'general',
        importance INTEGER DEFAULT 1,
        embedding TEXT,
        is_permanent INTEGER DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
INSERT INTO "memories" VALUES(1,'my sister is called Rosa','general',1,'[24.0, 1.0]',0,'2026-12-01 18:30:00','2026-12-01 18:30:00');
INSERT INTO "memories" VALUES(3,'the spare key is under the blue pot','general',1,'[35.0, 1.0]',0,'2026-12-01 18:30:00','2026-12-01 18:30:00');
INSERT INTO "memories" VALUES(4,'The boiler was serviced in May','home',3,'[30.0, 1.0]',1,'2026-12-01 18:30:00','2026-12-01 18:30:00');
INSERT INTO "memories" VALUES(5,'I like tea','general',1,NULL,0,'2026-12-01 18:30:00','2026-12-01 18:30:00');
CREATE TABLE preferences (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        preference_key TEXT NOT NULL UNIQUE,
        preference_value TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
INSERT INTO "preferences" VALUES(1,'voice','calm','2026-12-01 18:30:00','2026-12-01 18:30:00');
CREATE INDEX action_events_by_request ON action_events (request_id);
DELETE FROM "sqlite_sequence";
INSERT INTO "sqlite_sequence" VALUES('memories',5);
INSERT INTO "sqlite_sequence" VALUES('action_events',16);
INSERT INTO "sqlite_sequence" VALUES('preferences',1);
COMMIT;
