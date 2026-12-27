-- How many trials are in each phase and recruitment status?
SELECT phase_std, overall_status, COUNT(*) AS trial_count
FROM trials
GROUP BY phase_std, overall_status
ORDER BY phase_std, trial_count DESC, overall_status;
