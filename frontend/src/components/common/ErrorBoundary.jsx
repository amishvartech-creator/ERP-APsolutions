import { Component } from 'react';
import { AlertTriangle, RotateCcw } from 'lucide-react';

export default class ErrorBoundary extends Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false, errorMessage: '' };
  }

  static getDerivedStateFromError(error) {
    return { hasError: true, errorMessage: error?.message || 'Unexpected rendering error' };
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="erp-card p-8 max-w-lg mx-auto my-12 text-center">
          <div className="mx-auto mb-3 h-12 w-12 rounded-xl bg-rose-50 text-rose-600 flex items-center justify-center dark:bg-rose-950/50">
            <AlertTriangle className="h-6 w-6" />
          </div>
          <h2 className="text-lg font-bold text-slate-900 dark:text-white">Something went wrong</h2>
          <p className="mt-1.5 text-sm text-slate-500 dark:text-slate-400">{this.state.errorMessage}</p>
          <button
            onClick={() => window.location.reload()}
            className="mt-4 inline-flex items-center gap-2 erp-gradient-navy text-white px-4 py-2 rounded-xl text-sm font-semibold cursor-pointer"
          >
            <RotateCcw className="h-4 w-4" /> Reload Application
          </button>
        </div>
      );
    }
    return this.props.children;
  }
}
