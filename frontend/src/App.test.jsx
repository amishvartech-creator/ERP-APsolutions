import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import App from './App.jsx';

describe('ERP.APsolutions Frontend Bootstrap', () => {
  it('renders application brand and verified bootstrap status', () => {
    render(
      <MemoryRouter>
        <App />
      </MemoryRouter>
    );

    expect(screen.getByText('ERP.APsolutions')).toBeInTheDocument();
    expect(screen.getByText('Step 3 Frontend Shell Verified')).toBeInTheDocument();
  });
});
