CREATE OR REPLACE FUNCTION check_bug_status_transition()
RETURNS TRIGGER AS $$
DECLARE
    status_order TEXT[] := ARRAY['OPEN', 'IN_PROGRESS', 'IN_TESTING', 'FIXED', 'CLOSED'];
    old_idx INT;
    new_idx INT;
BEGIN
    -- Если статус фактически не изменился, пропускаем проверку
    IF NEW.status IS NOT DISTINCT FROM OLD.status THEN
        RETURN NEW;
    END IF;

    old_idx := array_position(status_order, OLD.status::text);
    new_idx := array_position(status_order, NEW.status::text);

    IF old_idx IS NULL OR new_idx IS NULL THEN
        RAISE EXCEPTION 'Invalid bug status transition: % -> %', OLD.status, NEW.status;
    END IF;

    -- Разрешён переход строго на следующий статус (new_idx = old_idx + 1)
    IF new_idx <> old_idx + 1 THEN
        RAISE EXCEPTION 'Cannot change bug status from % to % (only next step is allowed)',
            OLD.status, NEW.status;
    END IF;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_bugs_check_status_transition ON bugs;

CREATE TRIGGER trg_bugs_check_status_transition
BEFORE UPDATE OF status ON bugs
FOR EACH ROW
EXECUTE FUNCTION check_bug_status_transition();