-- nexora_ingest (WF-6): documents status + chunks via the RPC only
SET ROLE nexora_ingest;
SELECT nexora_test.expect_ok   ('IN-01', 'SELECT public.documents (owner re-check, 4.6)',
    $q$SELECT uploaded_by FROM public.documents WHERE id = 'dddddddd-0000-4000-8000-00000000000d'$q$);
SELECT nexora_test.expect_ok   ('IN-02', 'UPDATE documents.status',
    $q$UPDATE public.documents SET status = 'processing' WHERE id = 'dddddddd-0000-4000-8000-00000000000d'$q$);
SELECT nexora_test.expect_true ('IN-03', 'replace_document_chunks inserts 2 chunks and returns 2',
    $q$SELECT public.replace_document_chunks('dddddddd-0000-4000-8000-00000000000d',
         jsonb_build_array(
           jsonb_build_object('chunk_index',0,'page_number',1,'content','first',  'embedding', to_jsonb(array_fill(0.2::real, ARRAY[768]))),
           jsonb_build_object('chunk_index',1,'page_number',2,'content','second', 'embedding', to_jsonb(array_fill(0.3::real, ARRAY[768]))))) = 2$q$);
SELECT nexora_test.expect_true ('IN-04', 'Document is now indexed with chunk_count = 2',
    $q$SELECT status = 'indexed' AND chunk_count = 2 FROM public.documents WHERE id = 'dddddddd-0000-4000-8000-00000000000d'$q$);
SELECT nexora_test.expect_true ('IN-05', 'Re-index replaces old chunks (1 chunk now)',
    $q$SELECT public.replace_document_chunks('dddddddd-0000-4000-8000-00000000000d',
         jsonb_build_array(jsonb_build_object('chunk_index',0,'page_number',1,'content','only', 'embedding', to_jsonb(array_fill(0.4::real, ARRAY[768]))))) = 1$q$);
SELECT nexora_test.expect_ok   ('IN-06', 'EXECUTE ops.sweep_stuck_documents', 'SELECT ops.sweep_stuck_documents()');
SELECT nexora_test.expect_error('IN-10', 'SELECT public.sales',          'SELECT * FROM public.sales LIMIT 1');
SELECT nexora_test.expect_error('IN-11', 'SELECT public.customers',      'SELECT * FROM public.customers LIMIT 1');
SELECT nexora_test.expect_error('IN-12', 'SELECT analytics.v_sales',     'SELECT * FROM analytics.v_sales LIMIT 1');
SELECT nexora_test.expect_error('IN-13', 'INSERT chunks directly (must use the RPC)',
    $q$INSERT INTO public.document_chunks (document_id, chunk_index, page_number, content, embedding)
       VALUES ('dddddddd-0000-4000-8000-00000000000d', 9, 1, 'x', array_fill(0.1::real, ARRAY[768])::extensions.vector)$q$);
SELECT nexora_test.expect_error('IN-14', 'SELECT public.document_chunks', 'SELECT * FROM public.document_chunks LIMIT 1');
SELECT nexora_test.expect_error('IN-15', 'DELETE FROM public.documents',  'DELETE FROM public.documents');
SELECT nexora_test.expect_error('IN-16', 'UPDATE documents.visibility (not allowed column)',
    $q$UPDATE public.documents SET visibility = 'shared' WHERE id = 'dddddddd-0000-4000-8000-00000000000d'$q$);
SELECT nexora_test.expect_error('IN-17', 'UPDATE documents.uploaded_by (not allowed column)',
    $q$UPDATE public.documents SET uploaded_by = gen_random_uuid() WHERE id = 'dddddddd-0000-4000-8000-00000000000d'$q$);
SELECT nexora_test.expect_error('IN-18', 'SELECT public.audit_log',       'SELECT * FROM public.audit_log LIMIT 1');
RESET ROLE;
