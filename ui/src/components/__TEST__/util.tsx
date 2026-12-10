import { MetricsTimeSpanProvider } from '@scality/core-ui/dist/next';
import { render, screen, waitForElementToBeRemoved } from '@testing-library/react';
import React, { useState } from 'react';
import { IntlProvider } from 'react-intl';
import { QueryClient } from 'react-query';
import { Provider } from 'react-redux';
import { MemoryRouter } from 'react-router-dom';
import { applyMiddleware, compose, createStore } from 'redux';
import createSagaMiddleware from 'redux-saga';
import { StyleSheetManager, ThemeProvider } from 'styled-components';
import type { Middleware } from 'stylis';
import AlertProvider from '../../containers/AlertProvider';

import { ToastProvider } from '@scality/core-ui';
import { coreUIAvailableThemes } from '@scality/core-ui/dist/style/theme';
import StartTimeProvider from '../../containers/StartTimeProvider';
import reducer from '../../ducks/reducer';
import translations_en from '../../translations/en.json';
import { QueryClientProvider } from '../../QueryClientProvider';

const composeEnhancers =
  // @ts-expect-error - FIXME when you are working on it
  typeof window === 'object' && window.__REDUX_DEVTOOLS_EXTENSION_COMPOSE__
    ? // @ts-expect-error - FIXME when you are working on it
      window.__REDUX_DEVTOOLS_EXTENSION_COMPOSE__({})
    : compose;
const sagaMiddleware = createSagaMiddleware();
const enhancer = composeEnhancers(applyMiddleware(sagaMiddleware));
export const buildStore = () => createStore(reducer, enhancer);
export const waitForLoadingToFinish = () =>
  waitForElementToBeRemoved(() => [...screen.queryAllByLabelText(/loading/i), ...screen.queryAllByText(/loading/i)], {
    timeout: 4000,
  });

/**
 * StyleSheetManager + simplifiedStylesPlugin will remove <style> at the top
 * of the <head> tag, this will significantly reduce the time of your test when
 * you use `getByRole` of react testing library.
 */
const ALLOWED_RULES = ['display', 'visibility', 'pointer-events'];
const simplifiedStylesPlugin: Middleware = (element) => {
  if (element.type === 'decl') {
    const value = String(element.value);
    if (!ALLOWED_RULES.some((rule) => value.startsWith(`${rule}:`))) {
      element.return = '';
    }
  }
};

export const metalK8sConfig = {
  url: '/api/kubernetes',
  url_salt: '/api/salt',
  url_prometheus: '/api/prometheus',
  url_grafana: '/grafana',
  url_doc: '/docs',
  url_alertmanager: '/api/alertmanager',
  url_loki: '/api/loki',
  flags: ['dashboard', 'show_node_display_name'],
  ui_base_path: '/platform',
  url_support: 'https://github.com/scality/metalk8s/discussions/new',
};
export const createTestQueryClient = () =>
  new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
      },
    },
  });

export const TestQueryClientProvider = ({ children }: { children?: React.ReactNode }) => {
  const [queryClient] = useState(createTestQueryClient);
  return <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>;
};

export const AllTheProviders = (initialPath: string = '/') => {
  return ({ children }: { children: React.ReactNode }) => {
    const theme = coreUIAvailableThemes.darkRebrand;

    // When you use jest-preview, you need to set the environment variable JEST_PREVIEW at on.
    if (process.env.JEST_PREVIEW === 'on') {
      console.log('JEST_PREVIEW is on');
      return (
        <MemoryRouter initialEntries={[initialPath]}>
          <IntlProvider locale="en" messages={translations_en}>
            <ToastProvider>
              <Provider store={buildStore()}>
                <TestQueryClientProvider>
                  <MetricsTimeSpanProvider>
                    <StartTimeProvider>
                      <AlertProvider>
                        <ThemeProvider theme={theme}>{children}</ThemeProvider>
                      </AlertProvider>
                    </StartTimeProvider>
                  </MetricsTimeSpanProvider>
                </TestQueryClientProvider>
              </Provider>
            </ToastProvider>
          </IntlProvider>
        </MemoryRouter>
      );
    }

    return (
      <StyleSheetManager stylisPlugins={[simplifiedStylesPlugin]}>
        <MemoryRouter>
          <IntlProvider locale="en" messages={translations_en}>
            <ToastProvider>
              <Provider store={buildStore()}>
                <TestQueryClientProvider>
                  <MetricsTimeSpanProvider>
                    <StartTimeProvider>
                      <AlertProvider>
                        <ThemeProvider theme={theme}>{children}</ThemeProvider>
                      </AlertProvider>
                    </StartTimeProvider>
                  </MetricsTimeSpanProvider>
                </TestQueryClientProvider>
              </Provider>
            </ToastProvider>
          </IntlProvider>
        </MemoryRouter>
      </StyleSheetManager>
    );
  };
};

const customRender = (ui: React.ReactNode, options = {}, providersArgs: [string] = ['/']) =>
  render(ui, {
    wrapper: AllTheProviders(...providersArgs),
    ...options,
  });

// re-export everything
export * from '@testing-library/react';
// override render method
export { customRender as render };
// use this fake control to initialize the APIs and retrieve the data from the APIs.
export const FAKE_CONTROL_PLANE_IP = 'fake.control.plane.ip.invalid';
