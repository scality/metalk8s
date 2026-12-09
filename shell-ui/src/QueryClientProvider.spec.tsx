import { useQueryClient as useV5QueryClient } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import { useQueryClient as useV3QueryClient } from 'react-query';
import { ShellQueryClientProviders, queryClient, queryClientV5 } from './QueryClientProvider';

const Probe = () => {
  const v3 = useV3QueryClient();
  const v5 = useV5QueryClient();
  return (
    <>
      <span>{v3 === queryClient ? 'v3 client' : 'wrong v3 client'}</span>
      <span>{v5 === queryClientV5 ? 'v5 client' : 'wrong v5 client'}</span>
    </>
  );
};

describe('ShellQueryClientProviders', () => {
  it('gives children both a v3 and a v5 query client', () => {
    render(
      <ShellQueryClientProviders>
        <Probe />
      </ShellQueryClientProviders>,
    );

    expect(screen.getByText('v3 client')).toBeInTheDocument();
    expect(screen.getByText('v5 client')).toBeInTheDocument();
  });
});
