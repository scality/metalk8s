import type { UseQueryResult } from '@tanstack/react-query';
import { createContext } from 'react';
import type { Alert } from './services/alertUtils';

export const AlertContext = createContext<UseQueryResult<Alert[]> | null>(null);
