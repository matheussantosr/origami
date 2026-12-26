-- A Chrome user agent with a language preference more common in Firefox.
-- The rule reads only the headers. Texts and addresses are left out, so they can be used to test it.
CREATE OR REPLACE VIEW traffic AS
SELECT *,
    coalesce(
        user_agent = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36'
        AND accept_language = 'en-US,en;q=0.5', false) AS signature,
    coalesce(user_agent LIKE 'Mozilla/5.0 (%' AND accept_language IS NOT NULL, false) AS browser,
    length(opening) >= 60 AND left(opening, 80) IN (SELECT template FROM openings) AS template
FROM fingerprints JOIN replay USING (n);
