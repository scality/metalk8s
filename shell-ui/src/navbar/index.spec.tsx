import { CoreUiThemeProvider } from '@scality/core-ui/dist/components/coreuithemeprovider/CoreUiThemeProvider';
import { renderHook } from '@testing-library/react-hooks';
import { setupServer } from 'msw/node';
import React from 'react';
import { QueryClient } from 'react-query';
import { MemoryRouter } from 'react-router';

import { render, screen, waitFor, act } from '@testing-library/react';
import { useAuth } from 'oidc-react';
import { SolutionsNavbar } from '.';
import { WithInitFederationProviders } from '../FederatedApp';
import { configurationHandlers } from '../__TESTS__/configurationHandlers';
import NotificationCenterProvider from '../NotificationCenterProvider';
import { FirstTimeLoginProvider } from '../auth/FirstTimeLoginProvider';
import { ShellConfigProvider } from '../initFederation/ShellConfigProvider';
import { ShellHistoryProvider } from '../initFederation/ShellHistoryProvider';
import { ShellThemeSelectorProvider } from '../initFederation/ShellThemeSelectorProvider';
import { waitForLoadingToFinish } from './__TESTS__/utils';
import { LanguageProvider } from './lang';
import { useNavbar } from './navbarHooks';
import { QueryClientProvider } from '../QueryClientProvider';

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: false,
    },
  },
});
const server = setupServer(...configurationHandlers);

export const wrapper = ({ children }) => {
  return (
    <QueryClientProvider client={queryClient}>
      <ShellConfigProvider shellConfigUrl={'/shell/config.json'}>
        <ShellThemeSelectorProvider>
          {(theme) => (
            <CoreUiThemeProvider theme={theme}>
              <LanguageProvider>
                <NotificationCenterProvider>
                  <WithInitFederationProviders>
                    <MemoryRouter>
                      <FirstTimeLoginProvider>
                        <ShellHistoryProvider>
                          <SolutionsNavbar>{children}</SolutionsNavbar>
                        </ShellHistoryProvider>
                      </FirstTimeLoginProvider>
                    </MemoryRouter>
                  </WithInitFederationProviders>
                </NotificationCenterProvider>
              </LanguageProvider>
            </CoreUiThemeProvider>
          )}
        </ShellThemeSelectorProvider>
      </ShellConfigProvider>
    </QueryClientProvider>
  );
};

describe('useNavbar', () => {
  beforeAll(() =>
    server.listen({
      onUnhandledRequest: 'error',
    }),
  );
  beforeEach(() => {
    jest.resetModules();
  });
  afterEach(() => {
    server.resetHandlers();
    queryClient.clear();
  });
  afterAll(() => server.close());
  const expectedDefaultNavbarLinks = {
    logoHref: '',
    main: [
      {
        view: {
          app: {
            appHistoryBasePath: '',
            kind: 'metalk8s-ui',
            name: 'metalk8s.eu-west-1',
            url: 'http://localhost:3000',
            version: 'local-dev',
          },
          groups: undefined,
          icon: undefined,
          isFederated: true,
          navbarGroup: 'main',
          view: {
            label: {
              en: 'Platform',
              fr: 'Plateforme',
            },
            module: './FederableApp',
            path: '/',
            scope: 'metalk8s',
          },
        },
      },
      {
        view: {
          app: {
            appHistoryBasePath: '',
            kind: 'metalk8s-ui',
            name: 'metalk8s.eu-west-1',
            url: 'http://localhost:3000',
            version: 'local-dev',
          },
          groups: undefined,
          icon: undefined,
          isFederated: true,
          navbarGroup: 'main',
          view: {
            label: {
              en: 'Alerts',
              fr: 'Alertes',
            },
            module: './FederableApp',
            path: '/alerts',
            scope: 'metalk8s',
          },
        },
      },
    ],
    secondary: [],
    userDropdown: [],
  };
  it('should retrieve navbar configuration', async () => {
    //E
    const { result } = renderHook(() => useNavbar(), {
      wrapper,
    });
    await waitFor(() => {
      expect(result.current.getLinks()).toStrictEqual(expectedDefaultNavbarLinks);
    });
  });
  it('should set main navbar links', async () => {
    //S
    const { result } = renderHook(() => useNavbar(), {
      wrapper,
    });

    await waitFor(() => {
      expect(result.current.setMainLinks).toBeDefined();
    });

    //E
    act(() =>
      // @ts-expect-error - FIXME when you are working on it
      result.current.setMainLinks([expectedDefaultNavbarLinks.main[0]]),
    );

    //V
    await waitFor(() => {
      expect(result.current.getLinks()).toStrictEqual({
        ...expectedDefaultNavbarLinks,
        main: [expectedDefaultNavbarLinks.main[0]],
      });
    });
  });
  it('should set secondary navbar links', async () => {
    //S
    const { result } = renderHook(() => useNavbar(), {
      wrapper,
    });

    await waitFor(() => {
      expect(result.current.setSecondaryLinks).toBeDefined();
    });
    //E
    act(() =>
      // @ts-expect-error - FIXME when you are working on it
      result.current.setSecondaryLinks([expectedDefaultNavbarLinks.main[0]]),
    );
    //V
    await waitFor(() => {
      expect(result.current.getLinks()).toStrictEqual({
        ...expectedDefaultNavbarLinks,
        secondary: [expectedDefaultNavbarLinks.main[0]],
      });
    });
  });
  it('should set user dropdown links', async () => {
    //S
    const { result } = renderHook(() => useNavbar(), {
      wrapper,
    });
    //E
    await waitFor(() => {
      expect(result.current.setUserDropdownLinks).toBeDefined();
    });
    act(() =>
      // @ts-expect-error - FIXME when you are working on it
      result.current.setUserDropdownLinks([expectedDefaultNavbarLinks.main[0]]),
    );
    //V
    await waitFor(() => {
      expect(result.current.getLinks()).toStrictEqual({
        ...expectedDefaultNavbarLinks,
        userDropdown: [expectedDefaultNavbarLinks.main[0]],
      });
    });
  });
  it('should set logo link', async () => {
    //S
    const { result } = renderHook(() => useNavbar(), {
      wrapper,
    });
    //E
    await waitFor(() => {
      expect(result.current.setLogoLink).toBeDefined();
    });

    act(() => result.current.setLogoLink('http://localhost:3000'));
    //V
    await waitFor(() => {
      expect(result.current.getLinks()).toStrictEqual({
        ...expectedDefaultNavbarLinks,
        logoHref: 'http://localhost:3000',
      });
    });
  });
  it('should display the Notification Center for Platform Admin', async () => {
    //S
    render(<div></div>, {
      wrapper,
    });
    //E
    await waitForLoadingToFinish();
    //Verify the Notification Center is displayed in the Navbar
    expect(screen.getByRole('button', { name: /Notification Center/i })).toBeInTheDocument();
  });
  it('should hide the Notification Center for non Platform Admin', async () => {
    //S
    // @ts-ignore
    useAuth.mockImplementation(() => ({
      userData: {
        profile: {
          groups: ['group1'],
          email: 'test@test.invalid',
          name: 'user',
          sub: 'userID',
        },
      },
    }));
    render(<div></div>, {
      wrapper,
    });
    //E
    await waitForLoadingToFinish();
    //V
    expect(screen.queryByRole('button', { name: /Notification Center/i })).toBe(null);
  });
});
