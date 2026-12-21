import type { Logger } from '@opentelemetry/api-logs';
import { OTLPLogExporter } from '@opentelemetry/exporter-logs-otlp-http';
import { resourceFromAttributes } from '@opentelemetry/resources';
import { BatchLogRecordProcessor, LoggerProvider } from '@opentelemetry/sdk-logs';
import { useCurrentRoutePattern } from '@scality/core-ui/dist/components/routes/Routes.component';
import { setUIEventSink } from '@scality/core-ui/dist/telemetry';
import { useEffect, useLayoutEffect, useRef, useState } from 'react';

const SCOPE_NAME = 'shell-ui';

export function createPageViewLoggerProvider(logsUrl: string) {
  return new LoggerProvider({
    resource: resourceFromAttributes({ 'service.name': SCOPE_NAME }),
    processors: [
      new BatchLogRecordProcessor({
        exporter: new OTLPLogExporter({ url: logsUrl }),
        scheduledDelayMillis: 5000,
        maxExportBatchSize: 50,
      }),
    ],
  });
}

/**
 * Reports page views, and the usage events core-ui components send (such as
 * `ui.modal_action` and `ui.form_submit`), to the OTLP logs endpoint.
 */
export function PageViewTracker({ logsUrl }: { logsUrl: string }) {
  const pattern = useCurrentRoutePattern();
  const [logger, setLogger] = useState<Logger | null>(null);
  const currentPattern = useRef(pattern);
  useLayoutEffect(() => {
    currentPattern.current = pattern;
  });

  useEffect(() => {
    let provider: LoggerProvider;
    try {
      provider = createPageViewLoggerProvider(logsUrl);
      setLogger(provider.getLogger(SCOPE_NAME));
    } catch {
      // Telemetry must never break the UI.
      return;
    }

    const flushWhenHidden = () => {
      if (document.visibilityState === 'hidden') {
        provider.forceFlush().catch(() => undefined);
      }
    };
    document.addEventListener('visibilitychange', flushWhenHidden);

    return () => {
      document.removeEventListener('visibilitychange', flushWhenHidden);
      setLogger(null);
      provider.shutdown().catch(() => undefined);
    };
  }, [logsUrl]);

  useEffect(() => {
    if (!logger) {
      return;
    }
    // core-ui events carry the route they happened on; others get the current one.
    return setUIEventSink((name, attributes) => {
      logger.emit({
        eventName: name,
        timestamp: Date.now(),
        attributes: {
          ...(currentPattern.current ? { 'url.template': currentPattern.current } : {}),
          ...attributes,
        },
      });
    });
  }, [logger]);

  useEffect(() => {
    if (!logger || !pattern) {
      return;
    }
    try {
      logger.emit({
        eventName: 'ui.page_view',
        timestamp: Date.now(),
        attributes: { 'url.template': pattern },
      });
    } catch {
      // Telemetry must never break the UI.
    }
  }, [logger, pattern]);

  return null;
}
