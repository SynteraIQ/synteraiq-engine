-- Check exact currency value (case-sensitive!)

SELECT 
    proposal_no,
    amount,
    currency,
    '"' || currency || '"' as currency_with_quotes,
    length(currency) as currency_length,
    CASE 
        WHEN currency = 'Lacs' THEN '✅ Matches "Lacs"'
        WHEN currency = 'L' THEN '✅ Matches "L"'
        WHEN currency = 'Crores' THEN '✅ Matches "Crores"'
        WHEN currency = 'Cr' THEN '✅ Matches "Cr"'
        ELSE '❌ Unknown: "' || currency || '"'
    END as match_result
FROM capex_proposals
WHERE id = '29bca069-440f-49b4-9b1b-4bee3ba93180';

\echo ''
\echo 'Conversion Logic in Code:'
\echo '  if currency in ["Lacs", "L"]:'
\echo '      amount × 100,000'
\echo '  elif currency in ["Cr", "Crores"]:'
\echo '      amount × 10,000,000'
\echo '  else:'
\echo '      amount (no conversion - assumes rupees)'
\echo ''
\echo 'If currency does not match exactly, NO CONVERSION happens!'
\echo ''

