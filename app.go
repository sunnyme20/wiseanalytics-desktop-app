package main

import (
	"context"
	"fmt"

	"github.com/sunnyme20/wiseanlytics/pkg/app"
)

// App struct
type App struct {
	ctx     context.Context
	desktop *app.DesktopApp
}

// NewApp creates a new App application struct
func NewApp() *App {
	return &App{}
}

// startup is called when the app starts. The context is saved
// so we can call the runtime methods. It delegates all backend
// initialisation to the reusable DesktopApp from the backend module.
func (a *App) startup(ctx context.Context) {
	a.ctx = ctx

	da, err := app.InitDesktop()
	if err != nil {
		fmt.Printf("WiseTerminal: failed to initialise backend: %v\n", err)
		return
	}
	a.desktop = da
}

// shutdown is called when the app is shutting down.
func (a *App) shutdown(ctx context.Context) {
	if a.desktop != nil {
		a.desktop.Close()
	}
}

// ---------------------------------------------------------------------------
// Wails-bindable methods exposed to the frontend
// ---------------------------------------------------------------------------

// Greet returns a greeting for the given name.
func (a *App) Greet(name string) string {
	return fmt.Sprintf("Hello %s, welcome to WiseTerminal!", name)
}

// Login authenticates the user against the external auth API.
// Returns the token response on success, or an error description.
func (a *App) Login(username, password string) (map[string]interface{}, error) {
	if a.desktop == nil {
		return nil, fmt.Errorf("backend not initialised")
	}
	resp, err := a.desktop.Login(username, password)
	if err != nil {
		return nil, err
	}

	// Refresh the cached user from the database
	user, err := a.desktop.LastUser()
	if err == nil {
		a.desktop.User = user
	}

	return map[string]interface{}{
		"access_token":  resp.AccessToken,
		"refresh_token": resp.RefreshToken,
		"token_type":    resp.TokenType,
	}, nil
}

// GetAppInfo returns basic application information.
func (a *App) GetAppInfo() map[string]string {
	if a.desktop == nil || a.desktop.Config == nil {
		return map[string]string{
			"name":    "WiseTerminal",
			"version": "unknown",
			"env":     "unknown",
		}
	}
	return map[string]string{
		"name":    a.desktop.Config.App.Name,
		"version": a.desktop.Config.App.Version,
		"env":     a.desktop.Config.App.Environment,
	}
}

// GetCurrentUser returns the last logged-in user as a map, or nil if none.
func (a *App) GetCurrentUser() map[string]interface{} {
	if a.desktop == nil || a.desktop.User == nil {
		return nil
	}
	return map[string]interface{}{
		"user_id":       a.desktop.User.UserId,
		"user_name":     a.desktop.User.UserName,
		"email":         a.desktop.User.Email,
		"access_token":  a.desktop.User.AccessToken,
		"refresh_token": a.desktop.User.RefreshToken,
		"created_at":    a.desktop.User.CreatedAt,
		"updated_at":    a.desktop.User.UpdatedAt,
	}
}

// GetAllUsers returns all saved users (user_id, user_name, email) from the local database.
func (a *App) GetAllUsers() ([]map[string]interface{}, error) {
	if a.desktop == nil {
		return nil, fmt.Errorf("backend not initialised")
	}
	users, err := a.desktop.GetAllUsers()
	if err != nil {
		return nil, err
	}
	result := make([]map[string]interface{}, 0, len(users))
	for _, u := range users {
		result = append(result, map[string]interface{}{
			"user_id":    u.UserId,
			"user_name":  u.UserName,
			"email":      u.Email,
			"created_at": u.CreatedAt,
			"updated_at": u.UpdatedAt,
		})
	}
	return result, nil
}

// QuickLogin validates a saved user's access token and logs them in if still valid.
func (a *App) QuickLogin(userID string) (map[string]interface{}, error) {
	if a.desktop == nil {
		return nil, fmt.Errorf("backend not initialised")
	}

	resp, user, err := a.desktop.QuickLogin(userID)
	if err != nil {
		return nil, err
	}

	// Cache the user in the desktop app
	a.desktop.User = user

	return map[string]interface{}{
		"access_token":  resp.AccessToken,
		"refresh_token": resp.RefreshToken,
		"token_type":    resp.TokenType,
		"user": map[string]interface{}{
			"user_id":   user.UserId,
			"user_name": user.UserName,
			"email":     user.Email,
		},
	}, nil
}

// GetInstruments returns all instruments stored in memory, in the same format
// as the external API response so the frontend can consume it unchanged.
func (a *App) GetInstruments() (map[string]interface{}, error) {
	if a.desktop == nil {
		return nil, fmt.Errorf("backend not initialised")
	}
	return a.desktop.GetInstruments(), nil
}

// GetOptionInstruments returns all option instruments stored in memory.
func (a *App) GetOptionInstruments() (map[string]interface{}, error) {
	if a.desktop == nil {
		return nil, fmt.Errorf("backend not initialised")
	}
	return a.desktop.GetOptionInstruments(), nil
}

// GetConfigJSON returns the full application configuration as a JSON string.
func (a *App) GetConfigJSON() string {
	if a.desktop == nil || a.desktop.Config == nil {
		return "{}"
	}
	return a.desktop.ConfigJSON()
}

// GetDatabaseStatus returns a map of connection statuses.
func (a *App) GetDatabaseStatus() map[string]string {
	if a.desktop == nil {
		return map[string]string{"status": "not initialised"}
	}
	return a.desktop.DatabaseStatus()
}

// ---------------------------------------------------------------------------
// Broker operations (Wails-bound)
// ---------------------------------------------------------------------------

// BrokerLogin authenticates with a broker using credentials, stores the
// API key and access token in the OS keychain, and saves metadata to the DB.
func (a *App) BrokerLogin(userID, brokerName, apiKey, clientCode, password, totp string) (map[string]interface{}, error) {
	if a.desktop == nil {
		return nil, fmt.Errorf("backend not initialised")
	}
	return a.desktop.BrokerLogin(userID, brokerName, apiKey, clientCode, password, totp)
}

// BrokerLogout clears the broker's access token from the OS keychain.
// This does NOT remove the broker from the database — it only ends the session.
func (a *App) BrokerLogout(userID, brokerName string) error {
	if a.desktop == nil || a.desktop.Broker == nil {
		return fmt.Errorf("backend not initialised")
	}
	return a.desktop.Broker.ClearCredentials(userID, brokerName)
}

// BrokerRevoke removes a broker connection entirely — deletes the DB record
// and clears all keychain entries (API key + access token).
func (a *App) BrokerRevoke(userID, brokerName string) error {
	if a.desktop == nil || a.desktop.Broker == nil {
		return fmt.Errorf("backend not initialised")
	}
	return a.desktop.Broker.DeleteBroker(userID, brokerName)
}

// ListBrokers returns all saved broker connections for a given user.
func (a *App) ListBrokers(userID string) ([]map[string]interface{}, error) {
	if a.desktop == nil || a.desktop.Broker == nil {
		return nil, fmt.Errorf("backend not initialised")
	}
	brokers, err := a.desktop.Broker.ListBrokers(userID)
	if err != nil {
		return nil, err
	}
	result := make([]map[string]interface{}, 0, len(brokers))
	for _, b := range brokers {
		item := map[string]interface{}{
			"id":          b.ID,
			"user_id":     b.UserID,
			"broker_name": b.BrokerName,
			"client_id":   b.ClientID,
			"is_primary":  b.IsPrimary,
			"created_at":  b.CreatedAt,
			"updated_at":  b.UpdatedAt,
		}
		if b.ClientName != nil {
			item["client_name"] = *b.ClientName
		}
		result = append(result, item)
	}
	return result, nil
}

// ValidateBrokerSession checks if a stored broker session is still valid.
func (a *App) ValidateBrokerSession(userID, brokerName string) (map[string]interface{}, error) {
	if a.desktop == nil {
		return nil, fmt.Errorf("backend not initialised")
	}
	return a.desktop.ValidateBrokerSession(userID, brokerName)
}

// SetPrimaryBroker marks a broker as the primary for the user.
func (a *App) SetPrimaryBroker(userID, brokerName string) error {
	if a.desktop == nil {
		return fmt.Errorf("backend not initialised")
	}
	return a.desktop.SetPrimaryBroker(userID, brokerName)
}

// GetBrokerAPIKey retrieves the stored API key from the OS keychain.
func (a *App) GetBrokerAPIKey(userID, brokerName string) (string, error) {
	if a.desktop == nil || a.desktop.Broker == nil {
		return "", fmt.Errorf("backend not initialised")
	}
	return a.desktop.Broker.GetAPIKey(userID, brokerName)
}

// GetBrokerAccessToken retrieves the stored access token from the OS keychain.
func (a *App) GetBrokerAccessToken(userID, brokerName string) (string, error) {
	if a.desktop == nil || a.desktop.Broker == nil {
		return "", fmt.Errorf("backend not initialised")
	}
	return a.desktop.Broker.GetAccessToken(userID, brokerName)
}

// GetHistoricalDataForSymbol fetches historical candle data for a symbol via the broker.
// Parameters:
//   - userID:     the logged-in user's ID
//   - brokerName: the broker name (e.g. "angelone")
//   - symbolName: the trading symbol (e.g. "RELIANCE")
//   - exchange:   the exchange (e.g. "NSE")
//   - timeframe:  candle interval: "1m", "3m", "5m", "10m", "15m", "30m", "1h", "1d"
//   - fromDate:   start date in "2006-01-02 15:04" format (optional)
//   - toDate:     end date in "2006-01-02 15:04" format (optional)
func (a *App) GetHistoricalDataForSymbol(userID, brokerName, symbolName, exchange, timeframe, fromDate, toDate string) (map[string]interface{}, error) {
	if a.desktop == nil {
		return nil, fmt.Errorf("backend not initialised")
	}
	return a.desktop.GetHistoricalDataForSymbol(userID, brokerName, symbolName, exchange, timeframe, fromDate, toDate)
}
