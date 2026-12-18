import { useState, useEffect, useRef } from 'react';
import { useParams } from 'react-router';
import './AIAssistant.css';
import { AIRecommendations } from './AIRecommendations';
import { AIMedications } from './AIMedications';
import { AIChat } from './AIChat';
import { ThinkingIndicator } from './ThinkingIndicator';
import {
	OVERVIEW_THINKING_MESSAGES,
	RECOMMENDATIONS_THINKING_MESSAGES,
	MEDICATIONS_THINKING_MESSAGES,
} from './thinkingMessages';
import { useAppDispatch, useAppSelector } from '../../../store/hooks';
import { useMediaQuery } from '../../../hooks/useMediaQuery';
import {
	fetchAiOverview,
	fetchAiRecommendations,
	fetchAiMedications,
} from '../../../store/aiSlice';

export const AIAssistant = () => {
	const [open, setOpen] = useState(false);
	const isMobile = useMediaQuery('(max-width: 768px)');

	useEffect(() => {
		if (!isMobile || !open) return;

		const original = document.documentElement.style.overflow;
		document.documentElement.style.overflow = 'clip';

		return () => {
			document.documentElement.style.overflow = original;
		};
	}, [isMobile, open]);
	const [error, setError] = useState<string | null>(null);
	const [activeView, setActiveView] = useState<
		'recommendations' | 'medications' | 'chat' | null
	>(null);
	const [recommendationsView, setRecommendationsView] = useState<
		'card' | 'schedule' | 'success'
	>('card');
	const isScheduling = recommendationsView === 'schedule';

	const { id: patient_serial } = useParams();
	const dispatch = useAppDispatch();
	const session = useAppSelector((state) => state.session.session);

	useEffect(() => {
		if (session) return;

		setOpen(false);
		setActiveView(null);
		setRecommendationsView('card');
		setError(null);
	}, [session]);

	const aiCache = useAppSelector(
		(state) => state.ai.byPatient[patient_serial!],
	);
	const overview = aiCache?.overview ?? null;
	const overviewLoading = aiCache?.overviewStatus === 'loading';
	const recommendations = aiCache?.recommendations ?? null;
	const medications = aiCache?.medications ?? null;
	const actionLoading =
		aiCache?.recommendationsStatus === 'loading' ||
		aiCache?.medicationsStatus === 'loading';

	const overviewRequestInFlight = useRef(false);

	const loadOverview = async () => {
		if (overviewRequestInFlight.current) return;

		overviewRequestInFlight.current = true;
		setError(null);

		try {
			const result = await dispatch(fetchAiOverview(patient_serial!));

			if (fetchAiOverview.rejected.match(result) && !result.meta.condition) {
				setError(result.error.message ?? 'Failed to get AI overview');
			}
		} finally {
			overviewRequestInFlight.current = false;
		}
	};

	useEffect(() => {
		if (!open) return;

		loadOverview();
	}, [open, patient_serial]);

	const activeData =
		activeView === 'recommendations'
			? recommendations
			: activeView === 'medications'
				? medications
				: null;

	const actionThinking =
		!!activeView && activeView !== 'chat' && !activeData && !overviewLoading;
	const isThinking = overviewLoading || actionThinking;
	const isBusy = isThinking || actionLoading;
	const thinkingKey = overviewLoading ? 'overview' : (activeView ?? 'overview');
	const thinkingMessages = overviewLoading
		? OVERVIEW_THINKING_MESSAGES
		: activeView === 'recommendations'
			? RECOMMENDATIONS_THINKING_MESSAGES
			: MEDICATIONS_THINKING_MESSAGES;

	const handleBack = () => {
		if (isScheduling) return;
		setActiveView(null);
		setRecommendationsView('card');
	};

	const handleClose = () => {
		setOpen(false);
		setRecommendationsView('card');
		setError(null);
	};

	const handleQuickAction = async (
		action: 'recommendations' | 'medications',
	) => {
		if (actionLoading || !overview || isScheduling) return;

		setActiveView(action);
		setRecommendationsView('card');
		setError(null);

		if (action === 'recommendations') {
			const result = await dispatch(
				fetchAiRecommendations({ patientSerial: patient_serial! }),
			);

			if (
				fetchAiRecommendations.rejected.match(result) &&
				!result.meta.condition
			) {
				setError(result.error.message ?? 'Failed to get recommendations');
				setActiveView(null);
			}
		} else {
			const result = await dispatch(
				fetchAiMedications({ patientSerial: patient_serial! }),
			);

			if (fetchAiMedications.rejected.match(result) && !result.meta.condition) {
				setError(result.error.message ?? 'Failed to get medications');
				setActiveView(null);
			}
		}
	};

	return (
		<div className={`card ai-assistant${open ? ' ai-assistant--open' : ''}`}>
			<div className='ai-assistant__head'>
				<span className='ai-assistant__title'>
					<svg
						className='ai-assistant__sparkle'
						viewBox='0 0 24 24'
						fill='currentColor'
						aria-hidden='true'
					>
						<path d='M12 2.5l1.8 5.2 5.2 1.8-5.2 1.8L12 17.5l-1.8-5.2L5 10.5l5.2-1.8z' />
						<path d='M19 15l.8 2.2L22 18l-2.2.8-.8 2.2-.8-2.2L16 18l2.2-.8z' />
					</svg>
					AI Assistant
				</span>
				{open ? (
					<button
						type='button'
						className='ai-assistant__close'
						onClick={handleClose}
					>
						Close
					</button>
				) : (
					<span
						className={!session ? 'btn-tooltip-wrap' : undefined}
						data-tooltip={
							!session ? 'Start a session to use the AI assistant' : undefined
						}
					>
						<button
							type='button'
							className='ai-assistant__trigger'
							onClick={() => setOpen(true)}
							disabled={!session}
							aria-label='Open AI Assistant'
						>
							<svg viewBox='0 0 24 24' fill='currentColor' aria-hidden='true'>
								<path d='M12 2.5l1.8 5.2 5.2 1.8-5.2 1.8L12 17.5l-1.8-5.2L5 10.5l5.2-1.8z' />
								<path d='M19 15l.8 2.2L22 18l-2.2.8-.8 2.2-.8-2.2L16 18l2.2-.8z' />
							</svg>
							<span className='ai-assistant__trigger-label'>Open</span>
						</button>
					</span>
				)}
			</div>

			{!open && (
				<p className='ai-assistant__blurb'>
					Summarizes this patient's chart, flags critical findings, and surfaces
					suggested questions to ask during the visit. Ask it for follow-up
					recommendations, a review of current medications, or chat with it
					directly whenever you need a second pair of eyes.
				</p>
			)}

			{open && (
				<div className='ai-assistant__body'>
					{activeView && !isBusy && (
						<span
							className={isScheduling ? 'btn-tooltip-wrap' : undefined}
							data-tooltip={
								isScheduling ? 'Finish or cancel scheduling first' : undefined
							}
						>
							<button
								className='ai-back-btn'
								onClick={handleBack}
								disabled={isScheduling}
							>
								&#8592; Overview
							</button>
						</span>
					)}

					{error && <p className='ai-assistant__error'>{error}</p>}

					{isThinking && (
						<div className='ai-loading'>
							<ThinkingIndicator
								key={thinkingKey}
								messages={thinkingMessages}
							/>
						</div>
					)}

					{!activeView && !overviewLoading && overview?.ai_overview && (
						<div className='ai-placeholder-content ai-assistant__tab-content'>
							<div className='ai-message ai-ai'>
								<p>{overview.ai_overview.overview}</p>
							</div>
							{overview.ai_overview.critical_alerts?.length > 0 && (
								<div className='ai-message ai-critical'>
									<p className='ai-critical-heading'>Critical findings</p>
									<ul className='ai-critical-list'>
										{overview.ai_overview.critical_alerts.map(
											(finding: string, index: number) => (
												<li key={index}>{finding}</li>
											),
										)}
									</ul>
								</div>
							)}
							<div>
								{overview.ai_overview.suggested_questions?.map(
									(question: string, index: number) => (
										<p className='ai-message' key={index}>
											{question}
										</p>
									),
								)}
							</div>
						</div>
					)}

					{!activeView && !overviewLoading && !overview?.ai_overview && (
						<div className='ai-message ai-assistant__tab-content'>
							<p>No overview available.</p>
							<button
								type='button'
								className='ai-back-btn'
								onClick={loadOverview}
							>
								Retry
							</button>
						</div>
					)}

					{activeView === 'recommendations' && (
						<div key='recommendations' className='ai-assistant__tab-content'>
							<AIRecommendations
								data={recommendations}
								viewMode={recommendationsView}
								setViewMode={setRecommendationsView}
							/>
						</div>
					)}

					{activeView === 'medications' && (
						<div key='medications' className='ai-assistant__tab-content'>
							<AIMedications data={medications} />
						</div>
					)}

					{activeView === 'chat' && (
						<div
							key='chat'
							className='ai-assistant__tab-content ai-assistant__tab-content--chat'
						>
							<AIChat />
						</div>
					)}

					{overview && activeView !== 'chat' && !isBusy && (
						<div className='ai-quick-action'>
							<span
								className={
									isScheduling
										? 'btn-tooltip-wrap ai-quick-action-wrap'
										: 'ai-quick-action-wrap'
								}
								data-tooltip={
									isScheduling ? 'Finish or cancel scheduling first' : undefined
								}
							>
								<button
									type='button'
									className={`ai-quick-action-button${activeView === 'recommendations' ? ' active' : ''}`}
									disabled={isScheduling}
									onClick={() => handleQuickAction('recommendations')}
								>
									Recommendations
								</button>
							</span>
							<span
								className={
									isScheduling
										? 'btn-tooltip-wrap ai-quick-action-wrap'
										: 'ai-quick-action-wrap'
								}
								data-tooltip={
									isScheduling ? 'Finish or cancel scheduling first' : undefined
								}
							>
								<button
									type='button'
									className={`ai-quick-action-button${activeView === 'medications' ? ' active' : ''}`}
									disabled={isScheduling}
									onClick={() => handleQuickAction('medications')}
								>
									Medications
								</button>
							</span>
						</div>
					)}

					{activeView !== 'chat' && !isBusy && (
						<div className='ai-quick-action'>
							<span className='ai-quick-action-wrap'>
								<button
									type='button'
									className='ai-quick-action-button'
									disabled={isScheduling}
									onClick={() => setActiveView('chat')}
								>
									Chat
								</button>
							</span>
						</div>
					)}
				</div>
			)}
		</div>
	);
};
