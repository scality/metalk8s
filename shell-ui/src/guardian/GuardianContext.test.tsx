import { render, screen } from '@testing-library/react';
import { GuardianDrawerProvider, useAssistantBackground, useHandedAssistantBackground } from './GuardianContext';

jest.mock('../initFederation/ShellConfigProvider', () => ({ useShellConfig: () => ({ config: {} }) }));

const Page = ({ background }: { background: string }) => {
  useAssistantBackground(background);
  return null;
};

const Drawer = () => <div data-testid="drawer">{useHandedAssistantBackground() ?? 'none'}</div>;

const renderApp = (page: React.ReactNode) =>
  render(
    <GuardianDrawerProvider>
      <Drawer />
      {page}
    </GuardianDrawerProvider>,
  );

const withPage = (page: React.ReactNode) => (
  <GuardianDrawerProvider>
    <Drawer />
    {page}
  </GuardianDrawerProvider>
);

it('hands nothing over while no page asks for a background', () => {
  renderApp(null);
  expect(screen.getByTestId('drawer').textContent).toBe('none');
});

it('hands the background of the page on screen to the drawer', () => {
  renderApp(<Page background="linear-gradient(red, blue)" />);
  expect(screen.getByTestId('drawer').textContent).toBe('linear-gradient(red, blue)');
});

it('follows the page when its background changes', () => {
  const { rerender } = renderApp(<Page background="red" />);
  rerender(withPage(<Page background="blue" />));
  expect(screen.getByTestId('drawer').textContent).toBe('blue');
});

it('drops the background once the page unmounts', () => {
  const { rerender } = renderApp(<Page background="red" />);
  expect(screen.getByTestId('drawer').textContent).toBe('red');

  rerender(withPage(null));
  expect(screen.getByTestId('drawer').textContent).toBe('none');
});
