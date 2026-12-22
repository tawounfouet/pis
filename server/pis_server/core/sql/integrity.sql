-- Garanties que Django ne sait pas déclarer : clés étrangères composites, formes des périodes, déclencheurs.

-- ---------------------------------------------------------------- Valeurs temporelles
-- Forme JSON commune : {"kind":"DAY","date":"2026-11-12"} | {"kind":"MONTH","year":2026,"month":11}
--                      {"kind":"YEAR","year":2026}        | {"kind":"UNKNOWN"}
CREATE FUNCTION pis_temporal_ok(v jsonb) RETURNS boolean LANGUAGE plpgsql IMMUTABLE AS $$
BEGIN
  IF v IS NULL OR jsonb_typeof(v) <> 'object' THEN RETURN false; END IF;
  CASE v->>'kind'
    WHEN 'DAY' THEN
      IF v - 'kind' - 'date' <> '{}' OR coalesce(v->>'date','') !~ '^\d{4}-\d{2}-\d{2}$' THEN RETURN false; END IF;
      PERFORM make_date(substr(v->>'date',1,4)::int, substr(v->>'date',6,2)::int, substr(v->>'date',9,2)::int);
      RETURN true;
    WHEN 'MONTH' THEN
      RETURN v - 'kind' - 'year' - 'month' = '{}'
         AND coalesce(jsonb_typeof(v->'year') = 'number' AND jsonb_typeof(v->'month') = 'number', false)
         AND v->>'year' ~ '^\d{1,4}$' AND (v->>'year')::int BETWEEN 1 AND 9999
         AND v->>'month' ~ '^\d{1,2}$' AND (v->>'month')::int BETWEEN 1 AND 12;
    WHEN 'YEAR' THEN
      RETURN v - 'kind' - 'year' = '{}'
         AND coalesce(jsonb_typeof(v->'year') = 'number', false)
         AND v->>'year' ~ '^\d{1,4}$' AND (v->>'year')::int BETWEEN 1 AND 9999;
    WHEN 'UNKNOWN' THEN RETURN v - 'kind' = '{}';
    ELSE RETURN false;
  END CASE;
EXCEPTION WHEN datetime_field_overflow OR invalid_text_representation THEN RETURN false;
END $$;

-- Premier et dernier jour possibles d'une valeur. NULL si la valeur est inconnue.
CREATE FUNCTION pis_temporal_first(v jsonb) RETURNS date LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE v->>'kind'
    WHEN 'DAY'   THEN make_date(substr(v->>'date',1,4)::int, substr(v->>'date',6,2)::int, substr(v->>'date',9,2)::int)
    WHEN 'MONTH' THEN make_date((v->>'year')::int, (v->>'month')::int, 1)
    WHEN 'YEAR'  THEN make_date((v->>'year')::int, 1, 1) END $$;
CREATE FUNCTION pis_temporal_last(v jsonb) RETURNS date LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE v->>'kind'
    WHEN 'DAY'   THEN pis_temporal_first(v)
    WHEN 'MONTH' THEN (pis_temporal_first(v) + interval '1 month' - interval '1 day')::date
    WHEN 'YEAR'  THEN make_date((v->>'year')::int, 12, 31) END $$;

-- Période déclarée : {"start": valeur, "end": valeur | null}. end = null signifie « en cours ».
CREATE FUNCTION pis_period_ok(p jsonb) RETURNS boolean LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE
    WHEN jsonb_typeof(p) <> 'object' OR NOT (p ? 'start' AND p ? 'end') OR p - 'start' - 'end' <> '{}' THEN false
    WHEN NOT pis_temporal_ok(p->'start') THEN false
    WHEN p->'end' = 'null'::jsonb THEN true
    WHEN NOT pis_temporal_ok(p->'end') THEN false
    ELSE coalesce(pis_temporal_first(p->'start') <= pis_temporal_last(p->'end'), true) END $$;

ALTER TABLE registry_life_context ADD CONSTRAINT context_period_ok CHECK (period IS NULL OR pis_period_ok(period));
ALTER TABLE timeline_event_revision ADD CONSTRAINT revision_period_ok CHECK (effect_period IS NULL OR pis_period_ok(effect_period));

-- ---------------------------------------------------------------- Clés étrangères composites
-- Chaque référence porte space_id : un lien entre deux espaces est impossible.
ALTER TABLE documents_document_version ADD CONSTRAINT documents_document_version_fk1
  FOREIGN KEY (space_id, document_id) REFERENCES documents_document(space_id, id);
ALTER TABLE provenance_source_record ADD CONSTRAINT provenance_source_record_fk1
  FOREIGN KEY (space_id, source_id) REFERENCES provenance_source_system(space_id, id);
ALTER TABLE provenance_source_record ADD CONSTRAINT provenance_source_record_fk2
  FOREIGN KEY (space_id, document_version_id) REFERENCES documents_document_version(space_id, id);
ALTER TABLE registry_person ADD CONSTRAINT registry_person_fk1
  FOREIGN KEY (space_id, provenance_ref) REFERENCES provenance_source_record(space_id, id);
ALTER TABLE registry_primary_person_binding ADD CONSTRAINT registry_primary_person_binding_fk1
  FOREIGN KEY (space_id, person_id) REFERENCES registry_person(space_id, id);
ALTER TABLE registry_life_context ADD CONSTRAINT registry_life_context_fk1
  FOREIGN KEY (space_id, person_id) REFERENCES registry_person(space_id, id);
ALTER TABLE registry_life_context ADD CONSTRAINT registry_life_context_fk2
  FOREIGN KEY (space_id, provenance_ref) REFERENCES provenance_source_record(space_id, id);
ALTER TABLE timeline_event_revision ADD CONSTRAINT timeline_event_revision_fk1
  FOREIGN KEY (space_id, event_id) REFERENCES timeline_life_event(space_id, id);
ALTER TABLE timeline_event_revision ADD CONSTRAINT timeline_event_revision_fk2
  FOREIGN KEY (space_id, event_id, previous_id, previous_no) REFERENCES timeline_event_revision(space_id, event_id, id, revision_no);
ALTER TABLE timeline_event_subject ADD CONSTRAINT timeline_event_subject_fk1
  FOREIGN KEY (space_id, event_id, revision_no) REFERENCES timeline_event_revision(space_id, event_id, revision_no);
ALTER TABLE timeline_event_subject ADD CONSTRAINT timeline_event_subject_fk2
  FOREIGN KEY (space_id, person_id) REFERENCES registry_person(space_id, id);
ALTER TABLE timeline_event_context ADD CONSTRAINT timeline_event_context_fk1
  FOREIGN KEY (space_id, event_id, revision_no, person_id) REFERENCES timeline_event_subject(space_id, event_id, revision_no, person_id);
ALTER TABLE timeline_event_context ADD CONSTRAINT timeline_event_context_fk2
  FOREIGN KEY (space_id, context_id, person_id) REFERENCES registry_life_context(space_id, id, person_id);
ALTER TABLE provenance_assertion ADD CONSTRAINT provenance_assertion_fk1
  FOREIGN KEY (space_id, event_id) REFERENCES timeline_life_event(space_id, id);
ALTER TABLE provenance_assertion ADD CONSTRAINT provenance_assertion_fk2
  FOREIGN KEY (space_id, source_record_id) REFERENCES provenance_source_record(space_id, id);
ALTER TABLE timeline_revision_assertion ADD CONSTRAINT timeline_revision_assertion_fk1
  FOREIGN KEY (space_id, event_id, revision_no) REFERENCES timeline_event_revision(space_id, event_id, revision_no);
ALTER TABLE timeline_revision_assertion ADD CONSTRAINT timeline_revision_assertion_fk2
  FOREIGN KEY (space_id, event_id, predicate, assertion_id) REFERENCES provenance_assertion(space_id, event_id, predicate, id);
ALTER TABLE documents_evidence ADD CONSTRAINT documents_evidence_fk1
  FOREIGN KEY (space_id, document_version_id) REFERENCES documents_document_version(space_id, id);
ALTER TABLE documents_evidence ADD CONSTRAINT documents_evidence_fk2
  FOREIGN KEY (space_id, source_record_id) REFERENCES provenance_source_record(space_id, id);
ALTER TABLE documents_evidence_link ADD CONSTRAINT documents_evidence_link_fk1
  FOREIGN KEY (space_id, evidence_id) REFERENCES documents_evidence(space_id, id);
ALTER TABLE documents_evidence_link ADD CONSTRAINT documents_evidence_link_fk2
  FOREIGN KEY (space_id, assertion_id) REFERENCES provenance_assertion(space_id, id);
ALTER TABLE provenance_reconciliation_case ADD CONSTRAINT provenance_reconciliation_case_fk1
  FOREIGN KEY (space_id, event_id, base_revision_no) REFERENCES timeline_event_revision(space_id, event_id, revision_no);
ALTER TABLE provenance_case_candidate ADD CONSTRAINT provenance_case_candidate_fk1
  FOREIGN KEY (space_id, event_id, case_id, predicate) REFERENCES provenance_reconciliation_case(space_id, event_id, id, predicate);
ALTER TABLE provenance_case_candidate ADD CONSTRAINT provenance_case_candidate_fk2
  FOREIGN KEY (space_id, event_id, predicate, assertion_id) REFERENCES provenance_assertion(space_id, event_id, predicate, id);
ALTER TABLE provenance_resolution_decision ADD CONSTRAINT provenance_resolution_decision_fk1
  FOREIGN KEY (space_id, event_id, case_id, predicate) REFERENCES provenance_reconciliation_case(space_id, event_id, id, predicate);
ALTER TABLE provenance_resolution_decision ADD CONSTRAINT provenance_resolution_decision_fk2
  FOREIGN KEY (space_id, event_id, result_revision_no, predicate, chosen_assertion_id) REFERENCES timeline_revision_assertion(space_id, event_id, revision_no, predicate, assertion_id);
ALTER TABLE commitments_commitment_link ADD CONSTRAINT commitments_commitment_link_fk1
  FOREIGN KEY (space_id, commitment_id) REFERENCES commitments_commitment(space_id, id);
ALTER TABLE commitments_commitment_link ADD CONSTRAINT commitments_commitment_link_fk2
  FOREIGN KEY (space_id, event_id) REFERENCES timeline_life_event(space_id, id);
ALTER TABLE documents_document ADD CONSTRAINT document_current_fk
  FOREIGN KEY (space_id, id, current_version_no) REFERENCES documents_document_version(space_id, document_id, version_no) DEFERRABLE INITIALLY DEFERRED;
ALTER TABLE timeline_life_event ADD CONSTRAINT event_head_fk
  FOREIGN KEY (space_id, id, current_revision_id, current_revision_no) REFERENCES timeline_event_revision(space_id, event_id, id, revision_no) DEFERRABLE INITIALLY DEFERRED;

-- ---------------------------------------------------------------- Garanties posées en base
-- 1. Une révision publiée est complète : un sujet principal et une occurrence. Contrôle à la validation.
CREATE FUNCTION pis_revision_complete() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM timeline_event_subject s WHERE (s.space_id, s.event_id, s.revision_no, s.role)
                 = (NEW.space_id, NEW.event_id, NEW.revision_no, 'PRIMARY'))
  OR NOT EXISTS (SELECT 1 FROM timeline_revision_assertion a WHERE (a.space_id, a.event_id, a.revision_no, a.predicate)
                 = (NEW.space_id, NEW.event_id, NEW.revision_no, 'occurrence')) THEN
    RAISE EXCEPTION 'revision incomplete' USING ERRCODE = '23514', CONSTRAINT = 'revision_complete';
  END IF;
  RETURN NULL;
END $$;
CREATE CONSTRAINT TRIGGER revision_complete AFTER INSERT ON timeline_event_revision
  DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION pis_revision_complete();

-- 2. La tête d'un événement est toujours la révision ouverte. Contrôle à la validation.
CREATE FUNCTION pis_head_is_open() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM timeline_life_event e JOIN timeline_event_revision r ON r.id = e.current_revision_id
                 WHERE (e.space_id, e.id) = (NEW.space_id, NEW.event_id) AND r.superseded_at IS NULL) THEN
    RAISE EXCEPTION 'head is not the open revision' USING ERRCODE = '23514', CONSTRAINT = 'head_is_open';
  END IF;
  RETURN NULL;
END $$;
CREATE CONSTRAINT TRIGGER head_is_open AFTER INSERT OR UPDATE ON timeline_event_revision
  DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION pis_head_is_open();

-- 3. Le contenu enregistré ne se modifie pas. Seule la fermeture d'une révision est admise, une fois.
CREATE FUNCTION pis_frozen() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF TG_TABLE_NAME = 'timeline_event_revision' THEN
    IF OLD.superseded_at IS NULL AND NEW.superseded_at IS NOT NULL
       AND to_jsonb(OLD) - 'superseded_at' = to_jsonb(NEW) - 'superseded_at' THEN RETURN NEW; END IF;
  END IF;
  RAISE EXCEPTION '% is frozen', TG_TABLE_NAME USING ERRCODE = '23514', CONSTRAINT = 'frozen_row';
END $$;
CREATE TRIGGER frozen BEFORE UPDATE ON timeline_event_revision     FOR EACH ROW EXECUTE FUNCTION pis_frozen();
CREATE TRIGGER frozen BEFORE UPDATE ON timeline_event_subject      FOR EACH ROW EXECUTE FUNCTION pis_frozen();
CREATE TRIGGER frozen BEFORE UPDATE ON timeline_event_context      FOR EACH ROW EXECUTE FUNCTION pis_frozen();
CREATE TRIGGER frozen BEFORE UPDATE ON timeline_revision_assertion FOR EACH ROW EXECUTE FUNCTION pis_frozen();
CREATE TRIGGER frozen BEFORE UPDATE ON provenance_assertion        FOR EACH ROW EXECUTE FUNCTION pis_frozen();
CREATE TRIGGER frozen BEFORE UPDATE ON provenance_source_record    FOR EACH ROW EXECUTE FUNCTION pis_frozen();
CREATE TRIGGER frozen BEFORE UPDATE ON provenance_resolution_decision FOR EACH ROW EXECUTE FUNCTION pis_frozen();
