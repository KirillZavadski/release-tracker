CREATE OR REPLACE PROCEDURE sync_release_deadlines(
    p_release_id integer DEFAULT NULL,
    p_created_by_id integer DEFAULT NULL
)
LANGUAGE plpgsql
AS $$
DECLARE
    rec record;
    v_status text;
    v_title text;
    v_due_date date;
    v_is_test_ready boolean;
BEGIN
    FOR rec IN
        SELECT
            r.id AS release_id,
            r.service_id,
            r.version,
            r.status::text AS status_val,
            r.deadline,
            s.name AS service_name,
            s.user_id AS owner_id
        FROM releases r
        JOIN services s ON s.id = r.service_id
        WHERE p_release_id IS NULL OR r.id = p_release_id
    LOOP
        v_status := rec.status_val;

        -- 1. Проверяем, подошёл ли дедлайн (дата дедлайна наступила или прошла)
        IF rec.deadline IS NOT NULL
           AND rec.deadline::date <= CURRENT_DATE
           AND upper(v_status) <> 'DEPLOYED'
        THEN
            v_status := 'DEPLOYED';
        END IF;

        -- Явно приводим статус к типу столбца status_variable (с учётом схемы)
        UPDATE releases
        SET status = v_status::status_variable
        WHERE id = rec.release_id
          AND status::text IS DISTINCT FROM v_status;

        -- 2. Проверяем, находится ли релиз в тестовом статусе и есть ли дедлайн
        v_is_test_ready := (lower(v_status) IN ('testing', 'test', 'тест', 'в тестировании'))
                           AND rec.deadline IS NOT NULL;

        IF v_is_test_ready THEN
            v_title := 'Дедлайн.' || rec.service_name || ':' || rec.version;
            v_due_date := rec.deadline::date;

            IF EXISTS (
                SELECT 1
                FROM calendar_events
                WHERE release_id = rec.release_id
                  AND event_type = 'deadline'
            ) THEN
                UPDATE calendar_events
                SET
                    title = v_title,
                    due_date = v_due_date,
                    assignee_id = COALESCE(rec.owner_id, assignee_id),
                    created_by_id = COALESCE(p_created_by_id, created_by_id)
                WHERE release_id = rec.release_id
                  AND event_type = 'deadline';
            ELSE
                INSERT INTO calendar_events (
                    title,
                    due_date,
                    assignee_id,
                    created_by_id,
                    event_type,
                    release_id
                )
                VALUES (
                    v_title,
                    v_due_date,
                    rec.owner_id,
                    COALESCE(p_created_by_id, rec.owner_id),
                    'deadline',
                    rec.release_id
                );
            END IF;
        ELSE
            -- Если релиз уже перешёл в DEPLOYED (или не в тестовом статусе / без дедлайна), удаляем событие дедлайна
            DELETE FROM calendar_events
            WHERE release_id = rec.release_id
              AND event_type = 'deadline';
        END IF;
    END LOOP;

    COMMIT;
END;
$$;