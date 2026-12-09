import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import type { Alert } from '../services/alertUtils';
import { render } from './__TEST__/util';
import { AskGuardianButton } from './AskGuardianButton';

const mockAssistant = { ask: jest.fn(), isAvailable: true };
jest.mock('../hooks', () => ({
  ...jest.requireActual('../hooks'),
  useAskAssistant: () => mockAssistant,
}));

const alert = (overrides: Partial<Alert> = {}): Alert =>
  ({
    id: 'a1',
    severity: 'critical',
    description: 'Data volume /mnt/data-06 has been disabled.',
    summary: 'Data volume has been disabled',
    startsAt: '2026-11-26T15:27:21.120Z',
    endsAt: '2026-11-26T16:27:21.120Z',
    labels: { alertname: 'DataVolumeDisabled', severity: 'critical' },
    originalAlert: {},
    ...overrides,
  }) as Alert;

const askedQuestion = (call = 0) => mockAssistant.ask.mock.calls[call][0];

beforeEach(() => {
  mockAssistant.ask.mockReset();
});

describe('AskGuardianButton', () => {
  it('asks with what the row shows, and no id', async () => {
    render(<AskGuardianButton alert={alert()} />);

    await userEvent.click(screen.getByRole('button', { name: 'Ask Guardian about DataVolumeDisabled' }));

    expect(askedQuestion()).toBe(
      'Diagnose the critical alert DataVolumeDisabled, active since 2026-11-26T15:27:21.120Z: ' +
        'Data volume /mnt/data-06 has been disabled.',
    );
  });

  it('falls back to the summary, and says nothing more when there is neither', async () => {
    const { rerender } = render(<AskGuardianButton alert={alert({ description: '' })} />);
    await userEvent.click(screen.getByRole('button'));
    expect(askedQuestion(0)).toMatch(/: Data volume has been disabled$/);

    rerender(<AskGuardianButton alert={alert({ description: '', summary: undefined })} />);
    await userEvent.click(screen.getByRole('button'));
    expect(askedQuestion(1)).toBe(
      'Diagnose the critical alert DataVolumeDisabled, active since 2026-11-26T15:27:21.120Z',
    );
  });

  it('keeps the click to itself, so the row does not get selected', async () => {
    const selectRow = jest.fn();
    render(
      // biome-ignore lint/a11y/useKeyWithClickEvents lint/a11y/noStaticElementInteractions: stands for the selectable row
      <div onClick={selectRow}>
        <AskGuardianButton alert={alert()} />
      </div>,
    );

    await userEvent.click(screen.getByRole('button'));

    expect(mockAssistant.ask).toHaveBeenCalled();
    expect(selectRow).not.toHaveBeenCalled();
  });
});
