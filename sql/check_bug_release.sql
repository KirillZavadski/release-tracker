CREATE OR REPLACE FUNCTION check_bug_release_on_insert()
RETURNS TRIGGER AS $$
DECLARE
    rel_service_id INT;
BEGIN
    IF NEW.release_id IS NULL THEN
        RETURN NEW;
    END IF;

    SELECT service_id INTO rel_service_id
    FROM releases
    WHERE id = NEW.release_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Release with id=% does not exist', NEW.release_id;
    END IF;

    IF rel_service_id <> NEW.service_id THEN
        RAISE EXCEPTION 'Release id=% belongs to service %, not to service %',
            NEW.release_id, rel_service_id, NEW.service_id;
    END IF;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_bugs_check_release_insert ON bugs;

CREATE TRIGGER trg_bugs_check_release_insert
BEFORE INSERT ON bugs
FOR EACH ROW
EXECUTE FUNCTION check_bug_release_on_insert();