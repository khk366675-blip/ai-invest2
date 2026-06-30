# Requirements Document

## Introduction

This document specifies the requirements for improving the Portfolio Holdings UX and data flow in the ai-invest application. The current /portfolio screen has resolved crash issues, but there are significant usability problems with position input, deletion, and display structure. This feature will improve the portfolio holdings position input/deletion/display structure to make it practically usable.

## Glossary

- **Portfolio_Holdings_Component**: The React component that displays and manages portfolio positions on the /portfolio page
- **Position**: A single stock holding or candidate in the portfolio with associated data (code, name, weight, price, quantity)
- **Frontend_API_Route**: Next.js API route that proxies requests to the backend FastAPI server
- **Backend_Endpoint**: FastAPI endpoint that handles portfolio position operations
- **Weight_Calculation**: Automatic calculation of position weight based on average price and quantity
- **Visualization_Tracker**: The PortfolioManager component that uses localStorage for portfolio visualization
- **Server_Position_Data**: Portfolio position data stored in portfolio_positions.csv and managed by the backend

## Requirements

### Requirement 1: Position Deletion Functionality

**User Story:** As a portfolio manager, I want to delete positions from my portfolio, so that I can remove stocks I no longer hold or track.

#### Acceptance Criteria

1. WHEN a user clicks the delete button on a position, THE Frontend_API_Route SHALL send a DELETE request to the backend
2. THE Backend_Endpoint SHALL implement the DELETE method for `/portfolio/positions/{code}`
3. WHEN the deletion is successful, THE Portfolio_Holdings_Component SHALL refresh the position list
4. WHEN the deletion fails, THE Portfolio_Holdings_Component SHALL display an error message without crashing
5. THE Position SHALL be permanently removed from portfolio_positions.csv after successful deletion
6. WHEN the page is refreshed after deletion, THE Position SHALL remain deleted (persistence verification)

### Requirement 2: Automatic Weight Calculation

**User Story:** As a portfolio manager, I want the system to automatically calculate position weights based on price and quantity, so that I don't have to manually calculate and input weight percentages.

#### Acceptance Criteria

1. WHEN a user inputs average price and quantity for a position, THE System SHALL automatically calculate the purchase amount (평단가 × 수량)
2. THE System SHALL calculate the evaluation amount using current price if available, otherwise using average price (현재가 × 수량 or 평단가 × 수량)
3. THE System SHALL calculate total portfolio evaluation amount by summing all position evaluation amounts
4. THE System SHALL calculate current weight as (position evaluation amount / total evaluation amount × 100)
5. WHEN any position's price or quantity changes, THE System SHALL recalculate all position weights
6. WHEN a position is deleted, THE System SHALL recalculate remaining position weights to reflect the new total
7. THE Weight_Calculation SHALL handle edge cases (zero total, missing prices) without crashing

### Requirement 3: Visualization Tracker Integration

**User Story:** As a portfolio manager, I want my server-based portfolio positions to automatically sync with the visualization tracker, so that I have a consistent view across all portfolio features.

#### Acceptance Criteria

1. WHEN a position is added to Server_Position_Data, THE System SHALL automatically add it to Visualization_Tracker
2. WHEN a position is deleted from Server_Position_Data, THE System SHALL automatically remove it from Visualization_Tracker
3. THE Visualization_Tracker SHALL use the same position data structure as Server_Position_Data
4. WHEN position weights are recalculated, THE Visualization_Tracker SHALL reflect the updated weights
5. THE System SHALL handle synchronization failures gracefully without blocking position operations

### Requirement 4: UI Simplification

**User Story:** As a portfolio manager, I want a cleaner portfolio page layout, so that I can focus on my actual holdings without distraction.

#### Acceptance Criteria

1. THE Portfolio_Holdings_Component SHALL NOT display the summary cards for 양 비중, 현금 비중, 보유 종목, 후보 종목, 리스크, 신규 검토 여지
2. THE Portfolio_Holdings_Component SHALL NOT display the "신규 검토 여지는 …" explanation text
3. THE Portfolio_Holdings_Component SHALL NOT display the "현재 주요 경고 없음" box
4. THE Holdings_Section SHALL be displayed immediately below the page header
5. THE Page_Layout SHALL maintain responsive design on mobile and desktop

### Requirement 5: Position Input Form Enhancement

**User Story:** As a portfolio manager, I want to input positions using average price and quantity, so that the system can automatically manage weight calculations.

#### Acceptance Criteria

1. THE Position_Input_Form SHALL include fields for 종목코드, 종목명, 평단가, 수량
2. THE Position_Input_Form SHALL optionally include a field for 현재가
3. WHEN 현재가 is not provided, THE System SHALL use 평단가 for evaluation calculations
4. THE Position_Input_Form SHALL NOT require manual input of current_weight_pct
5. THE Position_Input_Form SHALL validate that 평단가 and 수량 are positive numbers
6. WHEN validation fails, THE System SHALL display error messages without crashing
7. THE Position_Input_Form SHALL display the calculated weight before submission

### Requirement 6: Error Handling and Validation

**User Story:** As a portfolio manager, I want clear error messages when operations fail, so that I can understand and fix issues.

#### Acceptance Criteria

1. WHEN a DELETE request returns HTTP 405, THE System SHALL display "삭제 기능 오류" error message
2. WHEN invalid input is provided, THE System SHALL display field-specific validation errors
3. WHEN the backend is unreachable, THE System SHALL display "서버 연결 실패" error message
4. THE System SHALL NOT crash when encountering errors
5. THE Error_Messages SHALL be displayed in Korean
6. WHEN an error occurs, THE System SHALL log the error details for debugging

### Requirement 7: Build and Deployment Verification

**User Story:** As a developer, I want the build process to succeed, so that the feature can be deployed to production.

#### Acceptance Criteria

1. THE Command `npm run build` SHALL complete successfully without errors
2. THE Build_Process SHALL generate all required static pages
3. THE TypeScript_Compiler SHALL report zero type errors
4. THE Build_Output SHALL include the updated portfolio pages

### Requirement 8: Manual Testing Scenarios

**User Story:** As a QA tester, I want to verify the feature works correctly through manual testing, so that users have a reliable experience.

#### Acceptance Criteria

1. WHEN LG전자 066570 is added with 평단가: 100000, 수량: 10, THE System SHALL calculate and display the correct weight
2. WHEN SK하이닉스 000660 is added with 평단가: 1900000, 수량: 1, THE System SHALL calculate and display the correct weight
3. WHEN both positions are added, THE System SHALL calculate weights based on total evaluation amount
4. WHEN one position is deleted, THE System SHALL recalculate the remaining position's weight to 100%
5. THE Visualization_Tracker SHALL reflect the same positions and weights as the holdings list
6. WHEN the page is refreshed, THE Positions SHALL persist correctly
