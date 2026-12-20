import React from 'react';
import { Card, CardContent, Typography, Box } from '@mui/material';
import { useAuth } from '../contexts/AuthContext';

// Upstream shipped this file empty, which broke the import in App.js.
// Minimal read-only profile view.
const Field = ({ label, value }) => (
  <Box sx={{ mb: 1.5 }}>
    <Typography variant="caption" color="text.secondary">
      {label}
    </Typography>
    <Typography variant="body1">{value || '—'}</Typography>
  </Box>
);

const Profile = () => {
  const { user } = useAuth();

  return (
    <Box>
      <Typography variant="h4" gutterBottom>
        Profile
      </Typography>
      <Card>
        <CardContent>
          <Field label="Username" value={user?.username} />
          <Field label="Name" value={`${user?.first_name || ''} ${user?.last_name || ''}`.trim()} />
          <Field label="Email" value={user?.email} />
          <Field label="Role" value={user?.role} />
          <Field label="Company" value={user?.company_name} />
          <Field label="Tax ID" value={user?.tax_id} />
        </CardContent>
      </Card>
    </Box>
  );
};

export default Profile;
